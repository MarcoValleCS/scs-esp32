"""Collegamento BLE con il satellite vocale."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import contextlib
import logging

from bleak.backends.characteristic import BleakGATTCharacteristic
from bleak.backends.device import BLEDevice
from bleak.exc import BleakError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection

from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo

from .adpcm import decode_packet
from .const import (
    AUDIO_CHAR_UUID,
    CTRL_CHAR_UUID,
    DOMAIN,
    EVT_HELLO,
)

_LOGGER = logging.getLogger(__name__)

EventCallback = Callable[[int, bytes], None]
AudioCallback = Callable[[bytes], None]


class SatelliteDevice:
    """Tiene il collegamento con il satellite e lo riapre quando cade."""

    def __init__(self, hass: HomeAssistant, address: str, name: str) -> None:
        self.hass = hass
        self.address = address.upper()
        self.name = name
        self.fw_version: str | None = None
        self.mtu: int | None = None
        self.on_event: EventCallback | None = None
        self.on_audio: AudioCallback | None = None
        self.packets = 0
        self.lost_packets = 0

        self._client: BleakClientWithServiceCache | None = None
        self._ble_device: BLEDevice | None = None
        self._task: asyncio.Task | None = None
        self._closing = False
        self._seen = asyncio.Event()
        self._disconnected = asyncio.Event()
        self._send_lock = asyncio.Lock()
        self._last_seq: int | None = None
        self._listeners: list[Callable[[], None]] = []

    @property
    def device_info(self) -> DeviceInfo:
        """Dispositivo nel registro di Home Assistant."""
        return DeviceInfo(
            connections={(CONNECTION_BLUETOOTH, self.address)},
            identifiers={(DOMAIN, self.address)},
            name=self.name,
            manufacturer="Seeed Studio",
            model="XIAO nRF54L15 Sense (satellite BLE)",
            sw_version=self.fw_version,
        )

    @property
    def connected(self) -> bool:
        """True se il collegamento GATT è aperto."""
        return self._client is not None and self._client.is_connected

    @callback
    def add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Registra chi va avvisato quando il collegamento cambia."""
        self._listeners.append(listener)

        def remove() -> None:
            with contextlib.suppress(ValueError):
                self._listeners.remove(listener)

        return remove

    @callback
    def _notify_listeners(self) -> None:
        for listener in list(self._listeners):
            listener()

    @callback
    def set_ble_device(self, ble_device: BLEDevice) -> None:
        """Aggiorna il BLEDevice con l'ultimo annuncio ricevuto."""
        self._ble_device = ble_device
        self._seen.set()

    @callback
    def start(self, entry: ConfigEntry) -> None:
        """Avvia il ciclo di collegamento in sottofondo."""
        self._task = entry.async_create_background_task(
            self.hass, self._run(), f"{DOMAIN} {self.address}"
        )

    async def stop(self) -> None:
        """Chiude il collegamento e ferma il ciclo."""
        self._closing = True
        self._seen.set()
        self._disconnected.set()
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        if self._client is not None:
            with contextlib.suppress(BleakError, TimeoutError, OSError):
                await self._client.disconnect()
            self._client = None

    def _current_ble_device(self) -> BLEDevice | None:
        return (
            bluetooth.async_ble_device_from_address(self.hass, self.address, True)
            or self._ble_device
        )

    async def _run(self) -> None:
        backoff = 2.0
        while not self._closing:
            ble_device = self._current_ble_device()
            if ble_device is None:
                self._seen.clear()
                with contextlib.suppress(TimeoutError):
                    async with asyncio.timeout(60):
                        await self._seen.wait()
                continue

            try:
                await self._connect(ble_device)
            except (BleakError, TimeoutError, OSError) as err:
                _LOGGER.debug("%s: collegamento non riuscito: %s", self.address, err)
            else:
                backoff = 2.0
                await self._disconnected.wait()

            if self._closing:
                break
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 60.0)

    async def _connect(self, ble_device: BLEDevice) -> None:
        self._disconnected.clear()
        client = await establish_connection(
            BleakClientWithServiceCache,
            ble_device,
            self.name,
            disconnected_callback=self._on_disconnect,
            ble_device_callback=lambda: self._current_ble_device() or ble_device,
            max_attempts=3,
        )
        try:
            self._client = client
            self._last_seq = None
            self.mtu = client.mtu_size
            await client.start_notify(CTRL_CHAR_UUID, self._on_ctrl)
            await client.start_notify(AUDIO_CHAR_UUID, self._on_audio)
            # Leggere CTRL restituisce lo stesso messaggio HELLO (versione firmware)
            hello = await client.read_gatt_char(CTRL_CHAR_UUID)
        except BaseException:
            self._client = None
            with contextlib.suppress(BleakError, TimeoutError, OSError):
                await client.disconnect()
            raise

        _LOGGER.info("%s: collegato, MTU %s", self.address, self.mtu)
        self._notify_listeners()
        self._on_ctrl(None, hello)

    def _on_disconnect(self, _client: object) -> None:
        self.hass.loop.call_soon_threadsafe(self._handle_disconnect)

    @callback
    def _handle_disconnect(self) -> None:
        if self._client is None and self._disconnected.is_set():
            return
        _LOGGER.info("%s: scollegato", self.address)
        self._client = None
        self._disconnected.set()
        self._notify_listeners()

    def _on_ctrl(self, _char: BleakGATTCharacteristic | None, data: bytearray) -> None:
        if not data:
            return
        payload = bytes(data)
        if payload[0] == EVT_HELLO and len(payload) >= 5:
            self.fw_version = f"{payload[2]}.{payload[3]}.{payload[4]}"
            _LOGGER.info(
                "%s: firmware %s, protocollo %s",
                self.address,
                self.fw_version,
                payload[1],
            )
        if self.on_event is not None:
            self.on_event(payload[0], payload)

    def _on_audio(self, _char: BleakGATTCharacteristic, data: bytearray) -> None:
        try:
            seq, pcm = decode_packet(bytes(data))
        except ValueError as err:
            _LOGGER.debug("%s: pacchetto audio scartato: %s", self.address, err)
            return
        self.packets += 1
        if self._last_seq is not None:
            missing = (seq - self._last_seq - 1) & 0xFF
            if missing:
                self.lost_packets += missing
        self._last_seq = seq
        if self.on_audio is not None:
            self.on_audio(pcm)

    @callback
    def reset_audio_stats(self) -> None:
        """Azzera i contatori dei pacchetti (a ogni nuova frase)."""
        self._last_seq = None
        self.packets = 0
        self.lost_packets = 0

    async def send(self, data: bytes) -> None:
        """Scrive un comando sulla caratteristica CTRL."""
        client = self._client
        if client is None or not client.is_connected:
            return
        async with self._send_lock:
            try:
                await client.write_gatt_char(CTRL_CHAR_UUID, data, response=True)
            except (BleakError, TimeoutError, OSError) as err:
                _LOGGER.debug("%s: comando %s non inviato: %s", self.address, data.hex(), err)

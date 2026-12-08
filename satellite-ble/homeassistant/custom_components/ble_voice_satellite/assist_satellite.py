"""Entità assist_satellite del satellite vocale BLE."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
import logging

from homeassistant.components.assist_pipeline import (
    PipelineEvent,
    PipelineEventType,
    PipelineStage,
)
from homeassistant.components.assist_satellite import (
    AssistSatelliteConfiguration,
    AssistSatelliteEntity,
    AssistSatelliteEntityDescription,
    AssistSatelliteWakeWord,
)
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import BleVoiceSatelliteConfigEntry
from .const import (
    CMD_STATE,
    CMD_STOP_AUDIO,
    DOMAIN,
    EVT_AUDIO_END,
    EVT_HELLO,
    EVT_WAKE,
    STATE_ERROR,
    STATE_IDLE,
    STATE_LISTENING,
    STATE_PROCESSING,
    STATE_RESPONDING,
    WAKE_WORDS,
)
from .device import SatelliteDevice

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BleVoiceSatelliteConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Crea l'entità del satellite."""
    async_add_entities([BleVoiceSatellite(entry.runtime_data)])


class BleVoiceSatellite(AssistSatelliteEntity):
    """Satellite Assist che ascolta da un XIAO nRF54L15 via Bluetooth LE."""

    entity_description = AssistSatelliteEntityDescription(key="assist_satellite")
    _attr_has_entity_name = True
    _attr_name = None

    def __init__(self, device: SatelliteDevice) -> None:
        self._device = device
        self._attr_unique_id = f"{device.address}-assist_satellite"
        self._attr_device_info = device.device_info
        self._queue: asyncio.Queue[bytes | None] | None = None

    @property
    def available(self) -> bool:
        """Disponibile solo con il collegamento BLE aperto."""
        return self._device.connected

    @property
    def pipeline_entity_id(self) -> str | None:
        """Select della pipeline (cercata ogni volta: può nascere dopo)."""
        return er.async_get(self.hass).async_get_entity_id(
            Platform.SELECT, DOMAIN, f"{self._device.address}-pipeline"
        )

    @property
    def vad_sensitivity_entity_id(self) -> str | None:
        """Select della sensibilità di fine frase."""
        return er.async_get(self.hass).async_get_entity_id(
            Platform.SELECT, DOMAIN, f"{self._device.address}-vad_sensitivity"
        )

    async def async_added_to_hass(self) -> None:
        """Collega i callback del dispositivo."""
        await super().async_added_to_hass()
        self._device.on_event = self._on_device_event
        self._device.on_audio = self._on_device_audio
        self.async_on_remove(self._device.add_listener(self._on_connection_change))

    async def async_will_remove_from_hass(self) -> None:
        """Stacca i callback."""
        self._device.on_event = None
        self._device.on_audio = None
        self._end_audio()
        await super().async_will_remove_from_hass()

    @callback
    def async_get_configuration(self) -> AssistSatelliteConfiguration:
        """La parola di attivazione è nel firmware: si può solo leggere."""
        return AssistSatelliteConfiguration(
            available_wake_words=[
                AssistSatelliteWakeWord(id=wid, wake_word=phrase, trained_languages=["en"])
                for wid, phrase in WAKE_WORDS.values()
            ],
            active_wake_words=[wid for wid, _ in WAKE_WORDS.values()],
            max_active_wake_words=1,
        )

    async def async_set_configuration(
        self, config: AssistSatelliteConfiguration
    ) -> None:
        """Nessuna configurazione modificabile da HA in questa versione."""

    # --- eventi dal satellite -------------------------------------------

    @callback
    def _on_connection_change(self) -> None:
        if not self._device.connected:
            self._end_audio()
        self.async_write_ha_state()

    @callback
    def _on_device_event(self, event: int, data: bytes) -> None:
        if event == EVT_WAKE:
            index = data[1] if len(data) > 1 else 0
            score = data[2] if len(data) > 2 else 0
            # Indice sconosciuto (0xFF = tasto o comando START): niente parola
            phrase = WAKE_WORDS[index][1] if index in WAKE_WORDS else None
            _LOGGER.debug("%s: attivato da %s (%d/255)", self.entity_id, phrase, score)
            self._start_pipeline(phrase)
        elif event == EVT_AUDIO_END:
            _LOGGER.debug(
                "%s: fine audio dal satellite (motivo %s), pacchetti %d, persi %d",
                self.entity_id,
                data[1] if len(data) > 1 else "?",
                self._device.packets,
                self._device.lost_packets,
            )
            self._end_audio()
        elif event == EVT_HELLO and self._device.fw_version and self.device_entry:
            dr.async_get(self.hass).async_update_device(
                self.device_entry.id, sw_version=self._device.fw_version
            )

    @callback
    def _on_device_audio(self, pcm: bytes) -> None:
        if self._queue is not None:
            self._queue.put_nowait(pcm)

    # --- pipeline ----------------------------------------------------------

    @callback
    def _start_pipeline(self, phrase: str | None) -> None:
        self._end_audio()
        self._device.reset_audio_stats()
        queue: asyncio.Queue[bytes | None] = asyncio.Queue()
        self._queue = queue
        self.hass.async_create_background_task(
            self._run_pipeline(queue, phrase), f"{self.entity_id} pipeline"
        )

    @callback
    def _end_audio(self) -> None:
        if self._queue is not None:
            self._queue.put_nowait(None)
            self._queue = None

    async def _run_pipeline(
        self, queue: asyncio.Queue[bytes | None], phrase: str | None
    ) -> None:
        async def stream() -> AsyncIterator[bytes]:
            while (chunk := await queue.get()) is not None:
                yield chunk

        try:
            # Senza altoparlante la pipeline si ferma all'intento (niente TTS).
            await self.async_accept_pipeline_from_satellite(
                stream(),
                start_stage=PipelineStage.STT,
                end_stage=PipelineStage.INTENT,
                wake_word_phrase=phrase,
            )
        except Exception:
            _LOGGER.exception("%s: errore nella pipeline", self.entity_id)
            await self._device.send(bytes([CMD_STATE, STATE_ERROR]))
        finally:
            if self._queue is queue:
                self._end_audio()
                await self._device.send(bytes([CMD_STOP_AUDIO]))

    def on_pipeline_event(self, event: PipelineEvent) -> None:
        """Riporta sul LED del satellite cosa sta facendo la pipeline."""
        etype = event.type
        if etype == PipelineEventType.STT_START:
            self._send_state(STATE_LISTENING)
        elif etype in (PipelineEventType.STT_VAD_END, PipelineEventType.STT_END):
            if self._queue is not None:
                self._end_audio()
                self.hass.async_create_task(self._device.send(bytes([CMD_STOP_AUDIO])))
            if etype == PipelineEventType.STT_END and event.data:
                text = event.data.get("stt_output", {}).get("text")
                _LOGGER.info("%s: ho capito %r", self.entity_id, text)
        elif etype == PipelineEventType.INTENT_START:
            self._send_state(STATE_PROCESSING)
        elif etype == PipelineEventType.INTENT_END:
            response = (event.data or {}).get("intent_output", {}).get("response", {})
            ok = response.get("response_type") != "error"
            self._send_state(STATE_RESPONDING if ok else STATE_ERROR)
        elif etype == PipelineEventType.ERROR:
            _LOGGER.info("%s: errore Assist %s", self.entity_id, event.data)
            self._send_state(STATE_ERROR)

    @callback
    def _send_state(self, state: int) -> None:
        self.hass.async_create_task(self._device.send(bytes([CMD_STATE, state])))

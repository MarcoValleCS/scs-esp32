"""Satellite vocale Bluetooth LE per Assist (XIAO nRF54L15 Sense).

Il satellite riconosce da solo la parola di attivazione, poi manda l'audio
compresso (IMA ADPCM, 16 kHz) sulla caratteristica AUDIO. Questa integrazione
lo decodifica e lo passa alla pipeline di Assist come un satellite qualsiasi.
"""

from __future__ import annotations

from homeassistant.components import bluetooth
from homeassistant.components.bluetooth.match import ADDRESS, BluetoothCallbackMatcher
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS, EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import Event, HomeAssistant, callback

from .device import SatelliteDevice

PLATFORMS: list[Platform] = [Platform.SELECT, Platform.ASSIST_SATELLITE]

type BleVoiceSatelliteConfigEntry = ConfigEntry[SatelliteDevice]


async def async_setup_entry(
    hass: HomeAssistant, entry: BleVoiceSatelliteConfigEntry
) -> None:
    """Prepara il satellite e avvia il collegamento."""
    address: str = entry.data[CONF_ADDRESS]
    device = SatelliteDevice(hass, address, entry.title)
    entry.runtime_data = device

    @callback
    def _update_ble(
        service_info: bluetooth.BluetoothServiceInfoBleak,
        change: bluetooth.BluetoothChange,
    ) -> None:
        device.set_ble_device(service_info.device)

    entry.async_on_unload(
        bluetooth.async_register_callback(
            hass,
            _update_ble,
            BluetoothCallbackMatcher({ADDRESS: device.address}),
            bluetooth.BluetoothScanningMode.PASSIVE,
        )
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    device.start(entry)

    async def _stop(_event: Event) -> None:
        await device.stop()

    entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _stop))


async def async_unload_entry(
    hass: HomeAssistant, entry: BleVoiceSatelliteConfigEntry
) -> None:
    """Scollega il satellite."""
    await hass.config_entries.async_unload_platforms_or_raise(entry, PLATFORMS)
    await entry.runtime_data.stop()

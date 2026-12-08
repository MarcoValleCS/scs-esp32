"""Scelta della pipeline di Assist e della sensibilità di fine frase."""

from __future__ import annotations

from homeassistant.components.assist_pipeline import (
    AssistPipelineSelect,
    VadSensitivitySelect,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import BleVoiceSatelliteConfigEntry
from .const import DOMAIN
from .device import SatelliteDevice


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BleVoiceSatelliteConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Crea le due select del satellite."""
    device = entry.runtime_data
    async_add_entities(
        [PipelineSelect(hass, device), VadSelect(hass, device)]
    )


class PipelineSelect(AssistPipelineSelect):
    """Pipeline di Assist usata dal satellite."""

    _attr_has_entity_name = True

    def __init__(self, hass: HomeAssistant, device: SatelliteDevice) -> None:
        super().__init__(hass, DOMAIN, device.address)
        self._attr_device_info = device.device_info


class VadSelect(VadSensitivitySelect):
    """Quanto silenzio serve per capire che la frase è finita."""

    _attr_has_entity_name = True

    def __init__(self, hass: HomeAssistant, device: SatelliteDevice) -> None:
        super().__init__(hass, device.address)
        self._attr_device_info = device.device_info

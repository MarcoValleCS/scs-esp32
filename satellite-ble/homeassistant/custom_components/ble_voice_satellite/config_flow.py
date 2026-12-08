"""Aggiunta del satellite: dal rilevamento Bluetooth o scegliendolo da un elenco."""

from __future__ import annotations

from typing import Any

import probatio

from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import (
    BluetoothServiceInfoBleak,
    async_discovered_service_info,
)
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_ADDRESS

from .const import DOMAIN, SERVICE_UUID

DEFAULT_TITLE = "Satellite BLE"


def _title(info: BluetoothServiceInfoBleak) -> str:
    """Nome del satellite.

    Il nome viaggia nella risposta di scansione: con la scansione passiva
    Home Assistant non la riceve e come nome mette l'indirizzo.
    """
    name = info.name
    if not name or name.replace("-", ":").upper() == info.address.upper():
        return DEFAULT_TITLE
    return name


class BleVoiceSatelliteConfigFlow(ConfigFlow, domain=DOMAIN):
    """Config flow del satellite vocale BLE."""

    VERSION = 1

    def __init__(self) -> None:
        self._discovery_info: BluetoothServiceInfoBleak | None = None
        self._discovered: dict[str, str] = {}

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        """Satellite trovato dall'integrazione Bluetooth."""
        await self.async_set_unique_id(discovery_info.address)
        self._abort_if_unique_id_configured()
        if SERVICE_UUID not in discovery_info.service_uuids:
            return self.async_abort(reason="not_supported")
        self._discovery_info = discovery_info
        return await self.async_step_bluetooth_confirm()

    async def async_step_bluetooth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Chiede conferma prima di aggiungerlo."""
        assert self._discovery_info is not None
        name = _title(self._discovery_info)
        if user_input is not None:
            return self.async_create_entry(
                title=name, data={CONF_ADDRESS: self._discovery_info.address}
            )

        placeholders = {"name": name}
        self.context["title_placeholders"] = placeholders
        return self.async_show_form(
            step_id="bluetooth_confirm", description_placeholders=placeholders
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Sceglie un satellite tra quelli visti dal Bluetooth."""
        if user_input is not None:
            address = user_input[CONF_ADDRESS]
            await self.async_set_unique_id(address, raise_on_progress=False)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(
                title=self._discovered.get(address, DEFAULT_TITLE),
                data={CONF_ADDRESS: address},
            )

        await bluetooth.async_request_active_scan(self.hass)
        current = self._async_current_ids(include_ignore=False)
        for info in async_discovered_service_info(self.hass, True):
            if info.address in current or SERVICE_UUID not in info.service_uuids:
                continue
            self._discovered[info.address] = _title(info)

        if not self._discovered:
            return self.async_abort(reason="no_devices_found")

        return self.async_show_form(
            step_id="user",
            data_schema=probatio.Schema(
                {probatio.Required(CONF_ADDRESS): probatio.In(self._discovered)}
            ),
        )

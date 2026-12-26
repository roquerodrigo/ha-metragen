"""Fluxo de opções do metragen."""

from typing import TYPE_CHECKING, cast

import probatio
from homeassistant.config_entries import ConfigFlowResult, OptionsFlowWithReload
from homeassistant.const import CONF_SCAN_INTERVAL
from homeassistant.helpers import selector

from ..const import DEFAULT_SCAN_INTERVAL_SECONDS, MIN_SCAN_INTERVAL_SECONDS

if TYPE_CHECKING:
    from ..models import MetragenOptionsData


class MetragenOptionsFlow(OptionsFlowWithReload):
    """Edita as opções e recarrega a entry quando elas mudam."""

    async def async_step_init(
        self,
        user_input: MetragenOptionsData | None = None,
    ) -> ConfigFlowResult:
        """Gerencia as opções."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        options = cast("MetragenOptionsData", self.config_entry.options)
        return self.async_show_form(
            step_id="init",
            data_schema=probatio.Schema(
                {
                    probatio.Optional(
                        CONF_SCAN_INTERVAL,
                        default=options.get(
                            CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_SECONDS
                        ),
                    ): selector.NumberSelector(
                        selector.NumberSelectorConfig(
                            min=MIN_SCAN_INTERVAL_SECONDS,
                            step=10,
                            unit_of_measurement="s",
                            mode=selector.NumberSelectorMode.BOX,
                        ),
                    ),
                },
            ),
        )

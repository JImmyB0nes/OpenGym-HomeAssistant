from __future__ import annotations

import hashlib
import logging
import secrets
from typing import Any

import voluptuous as vol

from homeassistant.components import webhook
from homeassistant.config_entries import ConfigEntry, ConfigFlow, OptionsFlow
from homeassistant.const import CONF_URL

try:
    from homeassistant.config_entries import ConfigFlowResult
except ImportError:
    from homeassistant.data_entry_flow import FlowResult as ConfigFlowResult
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.network import NoURLAvailableError
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
)

from .api import OpenGymApiClient, OpenGymConnectionError, OpenGymError
from .const import (
    CONF_ASSIST_SENTENCES,
    CONF_COACH_AUTO_DEBRIEF,
    CONF_IMPORT_STATISTICS,
    DEFAULT_ASSIST_SENTENCES,
    DEFAULT_COACH_AUTO_DEBRIEF,
    DEFAULT_IMPORT_STATISTICS,
    CONF_AUTO_WEBHOOK,
    CONF_MAX_HEART_RATE,
    CONF_NAME,
    CONF_POLL_INTERVAL,
    CONF_REV_INTERVAL,
    CONF_REMOVE_SECRET,
    CONF_SECRET,
    CONF_TOKEN,
    CONF_WEBHOOK_ID,
    DEFAULT_MAX_HEART_RATE,
    DEFAULT_POLL_INTERVAL,
    DEFAULT_REV_INTERVAL,
    DOMAIN,
    EVENT_TYPES,
    MAX_POLL_INTERVAL,
    MAX_REV_INTERVAL,
    MIN_POLL_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)


def _pair_error(err: OpenGymError) -> str:
    if isinstance(err, OpenGymConnectionError) and err.status != 400:
        return "cannot_connect"
    return "invalid_code"


def _unique_id(user_id: str) -> str:
    return hashlib.sha256(user_id.encode()).hexdigest()[:32]


class OpenGymConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._url: str = ""
        self._token: str | None = None
        self._webhook_id = f"{DOMAIN}_{secrets.token_hex(8)}"

    def _reauth_entry(self) -> ConfigEntry:
        if hasattr(self, "_get_reauth_entry"):
            return self._get_reauth_entry()  # type: ignore[no-any-return]
        return self.hass.config_entries.async_get_entry(
            self.context["entry_id"]
        )

    def _reconfigure_entry(self) -> ConfigEntry:
        if hasattr(self, "_get_reconfigure_entry"):
            return self._get_reconfigure_entry()  # type: ignore[no-any-return]
        return self.hass.config_entries.async_get_entry(
            self.context["entry_id"]
        )

    async def _async_user_id(self, token: str) -> str:
        try:
            me = await OpenGymApiClient(self.hass, self._url, token).me()
        except OpenGymError:
            return ""
        user = me.get("user")
        return str(user.get("id") or "") if isinstance(user, dict) else ""

    @staticmethod
    def async_get_options_flow(
        config_entry: ConfigEntry,
    ) -> "OpenGymOptionsFlow":
        return OpenGymOptionsFlow(config_entry)

    async def async_step_reauth(
        self, entry_data: dict[str, Any]
    ) -> ConfigFlowResult:
        self._url = entry_data[CONF_URL]
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            client = OpenGymApiClient(self.hass, self._url)
            try:
                token = await client.redeem_pairing_code(user_input["code"].strip())
            except OpenGymError as err:
                _LOGGER.debug("openGym: re-pairing failed: %s", err)
                return self.async_show_form(
                    step_id="reauth_confirm",
                    data_schema=vol.Schema({vol.Required("code"): cv.string}),
                    errors={"base": _pair_error(err)},
                    description_placeholders={"url": self._url},
                )
            entry = self._reauth_entry()
            user_id = await self._async_user_id(token)
            if user_id and len(entry.unique_id or "") == 32 and _unique_id(user_id) != entry.unique_id:
                return self.async_abort(reason="wrong_account")
            return self.async_update_reload_and_abort(
                entry,
                data={**entry.data, CONF_TOKEN: token},
            )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required("code"): cv.string}),
            description_placeholders={"url": self._url},
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        errors: dict[str, str] = {}
        if user_input is not None:
            url = user_input[CONF_URL].strip().rstrip("/")
            client = OpenGymApiClient(self.hass, url)
            try:
                await client.check_connection()
            except OpenGymError as err:
                _LOGGER.warning("openGym: %s not reachable: %s", url, err)
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("openGym: unexpected error checking %s", url)
                errors["base"] = "unknown"
            else:
                self._url = url
                return await self.async_step_pair()
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_URL): cv.string}),
            errors=errors,
        )

    async def async_step_pair(
        self, user_input: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        errors: dict[str, str] = {}
        if user_input is not None:
            client = OpenGymApiClient(self.hass, self._url)
            try:
                self._token = await client.redeem_pairing_code(
                    user_input["code"].strip()
                )
            except OpenGymError as err:
                _LOGGER.warning("openGym: pairing failed: %s", err)
                errors["base"] = _pair_error(err)
            except Exception:  # noqa: BLE001
                _LOGGER.exception("openGym: unexpected error while pairing")
                errors["base"] = "unknown"
            else:
                user_id = await self._async_user_id(self._token)
                if user_id:
                    await self.async_set_unique_id(_unique_id(user_id))
                else:
                    await self.async_set_unique_id(secrets.token_hex(8))
                self._abort_if_unique_id_configured()
                auto_webhook = bool(user_input.get(CONF_AUTO_WEBHOOK))
                if auto_webhook and not user_input.get(CONF_SECRET, "").strip():
                    return self.async_create_entry(
                        title=user_input.get(CONF_NAME) or "openGym",
                        data={
                            CONF_URL: self._url,
                            CONF_TOKEN: self._token,
                            CONF_WEBHOOK_ID: self._webhook_id,
                            CONF_SECRET: "",
                            CONF_AUTO_WEBHOOK: True,
                        },
                    )
                return self.async_create_entry(
                    title=user_input.get(CONF_NAME) or "openGym",
                    data={
                        CONF_URL: self._url,
                        CONF_TOKEN: self._token,
                        CONF_WEBHOOK_ID: self._webhook_id,
                        CONF_SECRET: user_input.get(CONF_SECRET, "").strip(),
                        CONF_AUTO_WEBHOOK: False,
                    },
                )

        try:
            webhook_url = webhook.async_generate_url(self.hass, self._webhook_id)
        except NoURLAvailableError:
            webhook_url = f"<Home-Assistant-URL>/api/webhook/{self._webhook_id}"
        return self.async_show_form(
            step_id="pair",
            description_placeholders={
                "url": self._url,
                "webhook_url": webhook_url,
                "events": ", ".join(EVENT_TYPES),
                "poll_interval": str(DEFAULT_POLL_INTERVAL),
            },
            data_schema=vol.Schema(
                {
                    vol.Required("code"): cv.string,
                    vol.Optional(CONF_NAME, default="openGym"): cv.string,
                    vol.Optional(CONF_AUTO_WEBHOOK, default=True): cv.boolean,
                    vol.Optional(CONF_SECRET, default=""): cv.string,
                }
            ),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self._reconfigure_entry()
        errors: dict[str, str] = {}
        url = entry.data[CONF_URL]
        if user_input is not None:
            url = user_input[CONF_URL].strip().rstrip("/")
            client = OpenGymApiClient(self.hass, url)
            try:
                await client.check_connection()
            except OpenGymError as err:
                _LOGGER.warning("openGym: %s not reachable: %s", url, err)
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("openGym: unexpected error checking %s", url)
                errors["base"] = "unknown"
            else:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_URL: url}
                )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=vol.Schema({vol.Required(CONF_URL, default=url): cv.string}),
            errors=errors,
        )


class OpenGymOptionsFlow(OptionsFlow):
    def __init__(self, config_entry: ConfigEntry) -> None:
        self._entry = config_entry
        super().__init__()

    @property
    def entry(self) -> ConfigEntry:
        return self._entry

    async def async_step_init(self, user_input=None):
        if user_input is not None:
            options = dict(user_input)
            secret = str(options.pop(CONF_SECRET, "") or "").strip()
            remove_secret = bool(options.pop(CONF_REMOVE_SECRET, False))
            current = self.entry.data.get(CONF_SECRET) or ""
            new_secret = "" if remove_secret else (secret or current)
            secret_changed = new_secret != current
            if secret_changed:
                data = {**self.entry.data, CONF_SECRET: new_secret}
                if new_secret:
                    data[CONF_AUTO_WEBHOOK] = False
                self.hass.config_entries.async_update_entry(self.entry, data=data)
            if secret_changed and options == dict(self.entry.options):
                self.hass.async_create_task(
                    self.hass.config_entries.async_reload(self.entry.entry_id)
                )
            return self.async_create_entry(title="", data=options)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Optional(
                        CONF_POLL_INTERVAL,
                        default=self.entry.options.get(
                            CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL
                        ),
                    ): NumberSelector(
                        NumberSelectorConfig(
                            min=MIN_POLL_INTERVAL,
                            max=MAX_POLL_INTERVAL,
                            step=1,
                            mode=NumberSelectorMode.SLIDER,
                        )
                    ),
                    vol.Optional(
                        CONF_REV_INTERVAL,
                        default=self.entry.options.get(
                            CONF_REV_INTERVAL, DEFAULT_REV_INTERVAL
                        ),
                    ): NumberSelector(
                        NumberSelectorConfig(
                            min=0, max=MAX_REV_INTERVAL, step=5,
                            mode=NumberSelectorMode.BOX, unit_of_measurement="s",
                        )
                    ),
                    vol.Optional(
                        CONF_MAX_HEART_RATE,
                        default=self.entry.options.get(
                            CONF_MAX_HEART_RATE, DEFAULT_MAX_HEART_RATE
                        ),
                    ): NumberSelector(
                        NumberSelectorConfig(
                            min=100, max=230, step=1,
                            mode=NumberSelectorMode.BOX, unit_of_measurement="bpm",
                        )
                    ),
                    vol.Optional(
                        CONF_ASSIST_SENTENCES,
                        default=self.entry.options.get(
                            CONF_ASSIST_SENTENCES, DEFAULT_ASSIST_SENTENCES
                        ),
                    ): BooleanSelector(),
                    vol.Optional(
                        CONF_COACH_AUTO_DEBRIEF,
                        default=self.entry.options.get(
                            CONF_COACH_AUTO_DEBRIEF, DEFAULT_COACH_AUTO_DEBRIEF
                        ),
                    ): BooleanSelector(),
                    vol.Optional(CONF_SECRET, default=""): cv.string,
                    vol.Optional(CONF_REMOVE_SECRET, default=False): BooleanSelector(),
                    vol.Optional(
                        CONF_IMPORT_STATISTICS,
                        default=self.entry.options.get(
                            CONF_IMPORT_STATISTICS, DEFAULT_IMPORT_STATISTICS
                        ),
                    ): BooleanSelector(),
                }
            ),
        )

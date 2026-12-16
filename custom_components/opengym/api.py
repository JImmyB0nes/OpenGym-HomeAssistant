from __future__ import annotations

from typing import Any

import aiohttp

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession


class OpenGymError(Exception):
    pass


class OpenGymUnauthorizedError(OpenGymError):
    pass


class OpenGymConnectionError(OpenGymError):
    def __init__(self, message: str, status: int | None = None, body: str | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.body = body

    def server_message(self) -> tuple[str | None, str | None]:
        import json

        try:
            data = json.loads(self.body or "")
        except ValueError:
            return None, None
        if not isinstance(data, dict):
            return None, None
        return (
            str(data["error"]) if data.get("error") else None,
            str(data["code"]) if data.get("code") else None,
        )


class OpenGymConflictError(OpenGymError):
    def __init__(self, rev: int, state: dict[str, Any] | None) -> None:
        super().__init__(f"revision conflict (server rev {rev})")
        self.rev = rev
        self.state = state


class OpenGymFeatureOffError(OpenGymError):
    pass


def _rev(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


class OpenGymApiClient:
    def __init__(
        self,
        hass: HomeAssistant,
        url: str,
        token: str | None = None,
    ) -> None:
        self._session = async_get_clientsession(hass)
        self._url = url.rstrip("/")
        self.token = token

    @property
    def base_url(self) -> str:
        return self._url

    async def _request(
        self,
        method: str,
        path: str,
        *,
        payload: dict[str, Any] | None = None,
        params: dict[str, str] | None = None,
        auth: bool = True,
    ) -> dict[str, Any]:
        headers: dict[str, str] = {}
        if auth and self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        try:
            async with self._session.request(
                method,
                f"{self._url}{path}",
                json=payload,
                params=params,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp:
                if resp.status == 401:
                    raise OpenGymUnauthorizedError("not signed in")
                if resp.status == 409 and method == "PUT" and path == "/api/data":
                    try:
                        body = await resp.json(content_type=None)
                    except ValueError:
                        body = {}
                    if not isinstance(body, dict):
                        body = {}
                    state = body.get("state")
                    raise OpenGymConflictError(
                        _rev(body.get("rev")), state if isinstance(state, dict) else None
                    )
                if resp.status >= 400:
                    body = await resp.text()
                    raise OpenGymConnectionError(
                        f"{method} {path} -> {resp.status}: {body[:200]}",
                        status=resp.status,
                        body=body[:2000],
                    )
                if resp.content_type and "json" in resp.content_type:
                    data = await resp.json()
                    if not isinstance(data, dict):
                        raise OpenGymConnectionError(
                            f"{method} {path}: expected a JSON object, got {type(data).__name__}",
                            status=resp.status,
                        )
                    return data
                if method == "GET":
                    raise OpenGymConnectionError(
                        f"{method} {path}: expected JSON, got {resp.content_type or 'no content type'}",
                        status=resp.status,
                    )
                return {}
        except (aiohttp.ClientError, TimeoutError) as err:
            raise OpenGymConnectionError(
                f"{method} {path}: {err!r}"
            ) from err
        except ValueError as err:
            raise OpenGymConnectionError(f"{method} {path}: {err}") from err

    async def _optional(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        try:
            return await self._request(method, path, **kwargs)
        except OpenGymConnectionError as err:
            if err.status in (404, 503):
                raise OpenGymFeatureOffError(str(err)) from err
            raise


    async def check_connection(self) -> None:
        data = await self._request("GET", "/api/config", auth=False)
        if not isinstance(data, dict) or "invite_only" not in data:
            raise OpenGymConnectionError(
                "GET /api/config did not return openGym's JSON config"
            )

    async def redeem_pairing_code(self, code: str) -> str:
        data = await self._request(
            "POST", "/api/pair/redeem", payload={"code": code}, auth=False
        )
        token = data.get("token")
        if not token:
            raise OpenGymError("pair/redeem returned no token")
        self.token = token
        return token

    async def me(self) -> dict[str, Any]:
        data = await self._request("GET", "/api/me")
        if token := data.get("token"):
            self.token = token
        return data

    async def admin_users(self) -> list[dict[str, Any]] | None:
        try:
            data = await self._request("GET", "/api/admin/users")
        except OpenGymConnectionError as err:
            if err.status == 403:
                return None
            raise
        return data.get("users") or []

    async def connect_webhook(
        self, url: str, label: str, events: list[str]
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            "/api/integrations/connect",
            payload={
                "provider": "webhook",
                "url": url,
                "label": label,
                "events": events,
            },
        )


    async def get_state(self) -> tuple[dict[str, Any] | None, int]:
        data = await self._request("GET", "/api/data")
        if not isinstance(data, dict) or "state" not in data:
            raise OpenGymConnectionError("GET /api/data: answer without a state document")
        state = data.get("state")
        if state is not None and not isinstance(state, dict):
            raise OpenGymConnectionError("GET /api/data: the state document is not an object")
        return state, _rev(data.get("rev"))

    async def put_state(self, state: dict[str, Any], base_rev: int) -> dict[str, Any]:
        return await self._request(
            "PUT", "/api/data", payload={"state": state, "baseRev": base_rev}
        )

    async def get_rev(self) -> int:
        data = await self._optional("GET", "/api/data/rev")
        return _rev(data.get("rev"))

    async def nudge_check(self, day: str) -> dict[str, Any]:
        return await self._optional("GET", "/api/nudge-check", params={"date": day})


    async def start_rest_timer(self, seconds: float, device_id: str | None = None) -> None:
        payload: dict[str, Any] = {"seconds": seconds}
        if device_id:
            payload["deviceId"] = device_id
        await self._request("POST", "/api/push/rest-timer", payload=payload)

    async def cancel_rest_timer(self, device_id: str | None = None) -> None:
        payload: dict[str, Any] = {"deviceId": device_id} if device_id else {}
        await self._request("POST", "/api/push/rest-timer/cancel", payload=payload)


    async def coach_status(self) -> dict[str, Any]:
        return await self._optional("GET", "/api/coach/status")

    async def coach_review(self, note: str | None = None, lang: str | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {}
        if note:
            payload["note"] = note
        if lang:
            payload["lang"] = lang
        return await self._optional("POST", "/api/coach/review", payload=payload)

    async def coach_ask(self, text: str, lang: str | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {"text": text}
        if lang:
            payload["lang"] = lang
        return await self._optional("POST", "/api/coach/ask", payload=payload)

    async def coach_debrief(
        self, workout_id: str | None = None, lang: str | None = None
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {}
        if workout_id:
            payload["workoutId"] = str(workout_id)[:40]
        if lang:
            payload["lang"] = lang
        return await self._optional("POST", "/api/coach/debrief", payload=payload)

    async def coach_cohort(self) -> dict[str, Any]:
        return await self._optional("GET", "/api/coach/cohort")

    async def trainer_members(self, inactive_days: int = 7) -> dict[str, Any]:
        try:
            return await self._optional(
                "GET", "/api/trainer/members", params={"inactive": str(int(inactive_days))}
            )
        except OpenGymConnectionError as err:
            if err.status == 403:
                raise OpenGymFeatureOffError(str(err)) from err
            raise

    async def coach_resolve(
        self,
        accepted: list[str] | None = None,
        rejected: list[str] | None = None,
        dismissed: bool = False,
    ) -> None:
        payload: dict[str, Any] = {}
        if accepted is not None:
            payload["accepted"] = accepted
        if rejected is not None:
            payload["rejected"] = rejected
        if dismissed:
            payload["dismissed"] = True
        await self._optional("POST", "/api/coach/pending/resolve", payload=payload)


    async def watch_links(self) -> list[dict[str, Any]]:
        data = await self._optional("GET", "/api/watch/links")
        return list(data.get("links") or [])

    async def watch_events(self) -> dict[str, Any]:
        return await self._optional("GET", "/api/watch/events")


    async def list_integrations(self) -> dict[str, Any]:
        return await self._request("GET", "/api/integrations")

    async def list_integrations_optional(self) -> dict[str, Any]:
        return await self._optional("GET", "/api/integrations")

    async def integration_log(self, connection_id: str) -> dict[str, Any]:
        return await self._optional(
            "GET", "/api/integrations/log", params={"id": connection_id}
        )

    async def retry_integration(self, connection_id: str) -> dict[str, Any]:
        return await self._optional(
            "POST", "/api/integrations/retry", payload={"id": connection_id}
        )

    async def test_event(self, connection_id: str, event_type: str) -> dict[str, Any]:
        return await self._request(
            "POST",
            "/api/integrations/test",
            payload={"id": connection_id, "type": event_type},
        )

"""Atrapa Zernio (API v2): profile, logowanie, konta, pliki, posty i wyniki, w kształcie oficjalnej specyfikacji."""

import json

import httpx

KEY = "sk_zernio_good"
STORAGE_HOST = "zernio-media.r2.cloudflarestorage.com"
state: dict = {}


def reset() -> None:
    state.clear()
    state.update(profiles=[], accounts={}, connections={}, uploads=[], posts={}, metrics={}, calls=[], fail_create=0)


def add_account(account_id: str, platform: str, username: str, profile: str) -> None:
    state["accounts"][account_id] = {"id": account_id, "platform": platform, "username": username, "displayName": None,
                                     "profileId": profile, "status": "connected"}


def finish_login(connection_id: str, account_id: str, username: str) -> None:
    connection = state["connections"][connection_id]
    add_account(account_id, connection["platform"], username, connection["profileId"])
    connection.update(status="connected", accountIds=[account_id])


def settle(status: str, url: str | None = None, error: str = "") -> None:
    """Serwis zdecydował o wszystkich postach, które czekały."""
    for post in state["posts"].values():
        post["status"] = status
        post["platforms"][0].update(status=status, platformPostUrl=url, publishedAt="2026-12-23T10:00:00.000Z",
                                    error={"message": error} if error else None)


def _error(status: int, code: str, message: str = "") -> httpx.Response:
    return httpx.Response(status, json={"error": {"code": code, "type": "invalid_request", "message": message}})


def handler(request: httpx.Request) -> httpx.Response:
    if request.url.host == STORAGE_HOST:
        assert "authorization" not in request.headers  # klucz nie trafia do magazynu plików
        state["uploads"].append({"type": request.headers["content-type"], "size": len(request.read())})
        return httpx.Response(200)
    if request.headers.get("authorization") != f"Bearer {KEY}":
        return _error(401, "invalid_api_key")
    method, path, params = request.method, request.url.path.removeprefix("/v2/").split("/"), dict(request.url.params)
    body = json.loads(request.content or b"{}")
    assert method == "GET" or request.headers["idempotency-key"]
    state["calls"].append((method, "/".join(path)))
    match (method, *path):
        case ("GET", "profiles"):
            return httpx.Response(200, json={"data": [p for p in state["profiles"]
                                                      if params.get("externalId") in (None, p["externalId"])]})
        case ("POST", "profiles"):
            state["profiles"].append({"id": f"prof{len(state['profiles']) + 1}", **body})
            return httpx.Response(201, json=state["profiles"][-1])
        case ("GET", "accounts"):
            return httpx.Response(200, json={"data": [a for a in state["accounts"].values()
                                                      if (a["profileId"], a["platform"]) ==
                                                      (params["profileId"], params["platform"])]})
        case ("GET", "accounts", account_id, "publishing-limits"):
            return httpx.Response(200, json={"platform": "tiktok", "canPostMore": True, "privacyLevels": [
                {"value": "PUBLIC_TO_EVERYONE", "label": "Everyone"}, {"value": "SELF_ONLY", "label": "Only me"}]})
        case ("GET", "accounts", account_id):
            account = state["accounts"].get(account_id)
            return httpx.Response(200, json=account) if account else _error(404, "account_not_found")
        case ("DELETE", "accounts", account_id):
            return httpx.Response(202, json={"id": "job"}) if state["accounts"].pop(account_id, None) else \
                _error(404, "account_not_found")
        case ("POST", "connections"):
            connection_id = f"conn{len(state['connections']) + 1}"
            state["connections"][connection_id] = {"id": connection_id, "status": "awaiting_authorization",
                                                   "accountIds": [], "options": None, "error": None, **body}
            return httpx.Response(201, json={**state["connections"][connection_id],
                                             "authUrl": f"https://{body['platform']}.example.com/login"})
        case ("GET", "connections", connection_id):
            return httpx.Response(200, json=state["connections"][connection_id])
        case ("POST", "connections", connection_id, "complete"):
            finish_login(connection_id, f"acc-{body['optionIds'][0]}", body["optionIds"][0])
            return httpx.Response(200, json=state["connections"][connection_id])
        case ("POST", "media", "uploads"):
            return httpx.Response(201, json={"id": "up1", "uploadUrl": f"https://{STORAGE_HOST}/{body['filename']}?sig=x",
                                             "url": f"https://media.zernio.com/{body['filename']}"})
        case ("POST", "media", "uploads", _, "complete"):
            return httpx.Response(200, json={"id": "up1", "url": f"https://media.zernio.com/plik-{len(state['uploads'])}",
                                             "status": "completed"})
        case ("POST", "posts"):
            post_id = f"post{len(state['posts']) + 1}"
            status = "publishing" if body.get("publishNow") else "scheduled"
            post = {"id": post_id, "status": status, "externalId": body["externalId"], "body": body,
                    "platforms": [{"status": "pending", "platformPostUrl": None, "error": None}]}
            if state["fail_create"] == 400:
                return _error(400, "invalid_field_value", "Caption is too long")
            state["posts"][post_id] = post
            return _error(503, "unavailable") if state["fail_create"] == 503 else httpx.Response(202, json=post)
        case ("GET", "posts"):
            return httpx.Response(200, json={"data": [p for p in state["posts"].values()
                                                      if p["externalId"] == params["externalId"]]})
        case ("GET", "posts", post_id):
            post = state["posts"].get(post_id)
            return httpx.Response(200, json=post) if post else _error(404, "post_not_found")
        case ("DELETE", "posts", post_id):
            state["posts"].pop(post_id)
            return httpx.Response(200, json={"id": post_id, "deleted": True})
        case ("GET", "metrics", "posts"):
            return httpx.Response(200, json={"data": [{"postId": key, "metrics": state["metrics"].get(key, {})}
                                                      for key in params["postId"].split(",")]})
    return httpx.Response(404)

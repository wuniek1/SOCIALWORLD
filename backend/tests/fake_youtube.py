"""Atrapa YouTube Data API do testów: dwa kanały i kilka filmów."""

import io

import httpx
from PIL import Image

CHANNELS = {
    "UCaaaaaaaaaaaaaaaaaaaaaa": {"handle": "@kawatestowa", "title": "Kawa Testowa", "subs": "1200"},
    "UCbbbbbbbbbbbbbbbbbbbbbb": {"handle": "@konkurencja", "title": "Konkurencja", "subs": None},
    "UCcccccccccccccccccccccc": {"handle": "@malykanal", "title": "Mały Kanał", "subs": "500"},
    "UCdddddddddddddddddddddd": {"handle": "@gigant", "title": "Gigant", "subs": "2000000"},
}
VIDEOS = {
    "UUaaaaaaaaaaaaaaaaaaaaaa": [
        ("v1", "Short o espresso", "PT45S", "9000", "2026-12-18T10:00:00Z"),
        ("v2", "Short o mleku", "PT30S", "1000", "2026-12-15T10:00:00Z"),
        ("v3", "Short o ziarnach", "PT50S", "1200", "2026-12-10T10:00:00Z"),
        ("v4", "Poradnik drip", "PT12M3S", "5000", "2026-12-01T10:00:00Z"),
    ],
    "UUbbbbbbbbbbbbbbbbbbbbbb": [],
    "UUcccccccccccccccccccccc": [("c1", "Viral espresso", "PT40S", "20000", "2026-12-19T10:00:00Z")],
    "UUdddddddddddddddddddddd": [
        ("d1", "Duży film", "PT15M", "300000", "2026-12-17T10:00:00Z"),
        ("d2", "Duży short", "PT20S", "100000", "2026-12-16T10:00:00Z"),
    ],
}
SEARCH = {"espresso": ["v1", "c1", "d1", "d2"], "mleko": ["v2", "c1"]}


def _channel(channel_id: str) -> dict:
    data = CHANNELS[channel_id]
    stats = {"viewCount": "50000", "videoCount": "4"}
    if data["subs"]:
        stats["subscriberCount"] = data["subs"]
    else:
        stats["hiddenSubscriberCount"] = True
    return {
        "id": channel_id,
        "snippet": {"title": data["title"], "customUrl": data["handle"], "thumbnails": {"default": {"url": "https://i/x.jpg"}}},
        "statistics": stats,
        "contentDetails": {"relatedPlaylists": {"uploads": "UU" + channel_id[2:]}},
    }


def handler(request: httpx.Request) -> httpx.Response:
    params = request.url.params
    if params.get("key") != "AIza-good":
        return httpx.Response(400, json={"error": {"errors": [{"reason": "keyInvalid"}]}})
    resource = request.url.path.rsplit("/", 1)[-1]
    if resource == "channels":
        if "id" in params:
            found = [cid for cid in params["id"].split(",") if cid in CHANNELS]
        else:
            handle = "@" + params.get("forHandle", "").lstrip("@")
            found = [cid for cid, data in CHANNELS.items() if data["handle"] == handle]
        return httpx.Response(200, json={"items": [_channel(cid) for cid in found]})
    if resource == "playlistItems":
        videos = VIDEOS.get(params["playlistId"], [])
        return httpx.Response(200, json={"items": [{"contentDetails": {"videoId": v[0]}} for v in videos]})
    if resource == "videos":
        wanted = params["id"].split(",")
        items = [
            {"id": vid, "snippet": {"title": title, "publishedAt": published, "thumbnails": {}, "channelId": "UC" + playlist[2:]},
             "contentDetails": {"duration": duration}, "statistics": {"viewCount": views, "likeCount": "10", "commentCount": "2"}}
            for playlist, videos in VIDEOS.items() for vid, title, duration, views, published in videos if vid in wanted
        ]
        return httpx.Response(200, json={"items": items})
    if resource == "search":
        ids = SEARCH.get(params["q"], [])
        return httpx.Response(200, json={"items": [{"id": {"kind": "youtube#video", "videoId": vid}} for vid in ids]})
    return httpx.Response(404)


def route(request: httpx.Request) -> httpx.Response:
    from tests import fake_apify, fake_claude

    if request.url.host in {"i", "ig", "fb"}:
        return _picture()
    if request.url.host == "api.anthropic.com":
        return fake_claude.handler(request)
    if request.url.host == "api.apify.com":
        return fake_apify.handler(request)
    if request.url.host in {"api.higgsfield.ai", "cdn.higgsfield.test", "storage.higgsfield.test"}:
        from tests import fake_media

        return fake_media.higgsfield(request)
    if request.url.host == "api.elevenlabs.io":
        from tests import fake_media

        return fake_media.elevenlabs(request)
    if request.url.host in {"api.zernio.com", "zernio-media.r2.cloudflarestorage.com"}:
        from tests import fake_zernio

        return fake_zernio.handler(request)
    if request.url.host == "external.api.recraft.ai":
        from tests import fake_media

        return fake_media.recraft(request)
    if request.url.host == "api.openai.com":
        from tests import fake_openai

        return fake_openai.handler(request)
    return handler(request)


def _picture() -> httpx.Response:
    buffer = io.BytesIO()
    Image.new("RGBA", (300, 200), "#FFDB26").save(buffer, "PNG")
    return httpx.Response(200, content=buffer.getvalue())


def install(app) -> None:
    app.state.http = lambda: httpx.Client(transport=httpx.MockTransport(lambda request: route(request)))

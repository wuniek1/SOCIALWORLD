"""Atrapa YouTube Data API do testów: dwa kanały i kilka filmów."""

import httpx

CHANNELS = {
    "UCaaaaaaaaaaaaaaaaaaaaaa": {"handle": "@kawatestowa", "title": "Kawa Testowa", "subs": "1200"},
    "UCbbbbbbbbbbbbbbbbbbbbbb": {"handle": "@konkurencja", "title": "Konkurencja", "subs": None},
}
VIDEOS = {
    "UUaaaaaaaaaaaaaaaaaaaaaa": [
        ("v1", "Short o espresso", "PT45S", "9000", "2026-12-18T10:00:00Z"),
        ("v2", "Short o mleku", "PT30S", "1000", "2026-12-15T10:00:00Z"),
        ("v3", "Short o ziarnach", "PT50S", "1200", "2026-12-10T10:00:00Z"),
        ("v4", "Poradnik drip", "PT12M3S", "5000", "2026-12-01T10:00:00Z"),
    ],
    "UUbbbbbbbbbbbbbbbbbbbbbb": [],
}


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
            found = [params["id"]] if params["id"] in CHANNELS else []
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
            {"id": vid, "snippet": {"title": title, "publishedAt": published, "thumbnails": {}},
             "contentDetails": {"duration": duration}, "statistics": {"viewCount": views, "likeCount": "10", "commentCount": "2"}}
            for videos in VIDEOS.values() for vid, title, duration, views, published in videos if vid in wanted
        ]
        return httpx.Response(200, json={"items": items})
    return httpx.Response(404)


def install(app) -> None:
    app.state.http = lambda: httpx.Client(transport=httpx.MockTransport(handler))

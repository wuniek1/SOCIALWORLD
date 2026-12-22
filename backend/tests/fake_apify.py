"""Atrapa aktorów Apify: Instagram, TikTok i Facebook w formatach z ich dokumentacji."""

import json

import httpx

INSTAGRAM = [{
    "username": "kawa.mistrz", "fullName": "Kawa Mistrz", "followersCount": 85000, "postsCount": 412,
    "profilePicUrl": "https://ig/pic.jpg",
    "latestPosts": [
        {"shortCode": "A1", "type": "Video", "url": "https://www.instagram.com/p/A1/", "caption": "Latte art w 10 s",
         "likesCount": 9000, "commentsCount": 300, "timestamp": "2026-12-18T10:00:00.000Z"},
        {"shortCode": "A2", "type": "Sidecar", "url": "https://www.instagram.com/p/A2/", "caption": "5 błędów",
         "likesCount": 1200, "commentsCount": 80, "timestamp": "2026-12-15T10:00:00.000Z"},
        {"shortCode": "A3", "type": "Image", "url": "https://www.instagram.com/p/A3/", "caption": "Nowe ziarna",
         "likesCount": 800, "commentsCount": 20, "timestamp": "2026-12-10T10:00:00.000Z"},
    ],
}]
TIKTOK = [
    {"id": "t1", "text": "Espresso challenge", "createTimeISO": "2026-12-19T10:00:00.000Z",
     "authorMeta": {"name": "Barista.Ola", "nickName": "Barista Ola", "fans": 52000, "video": 180},
     "playCount": 400000, "diggCount": 30000, "commentCount": 500, "shareCount": 900,
     "webVideoUrl": "https://www.tiktok.com/@barista.ola/video/t1"},
    {"id": "t2", "text": "Mleko roślinne", "createTimeISO": "2026-12-12T10:00:00.000Z",
     "authorMeta": {"name": "barista.ola", "fans": 52000, "video": 180},
     "playCount": 20000, "diggCount": 900, "commentCount": 40, "shareCount": 10,
     "webVideoUrl": "https://www.tiktok.com/@barista.ola/video/t2"},
    {"errorCode": "user_private", "input": "prywatny.profil"},
]
FACEBOOK = [
    {"inputUrl": "https://www.facebook.com/KawiarniaPolska/", "pageName": "Kawiarnia Polska",
     "user": {"name": "Kawiarnia Polska", "profilePic": "https://fb/pic.jpg"}, "postId": "f1",
     "url": "https://www.facebook.com/KawiarniaPolska/posts/f1", "text": "Świąteczne menu", "time": "2026-12-17T08:00:00.000Z",
     "likes": 340, "comments": 25, "shares": 12, "viewsCount": 15000},
]
calls: list[dict] = []
status = 201


def handler(request: httpx.Request) -> httpx.Response:
    if request.headers.get("authorization") != "Bearer apify_api_good":
        return httpx.Response(401, json={"error": {"type": "user-or-token-not-found"}})
    if status != 201:
        return httpx.Response(status, json={"error": {"type": "error"}})
    actor = request.url.path.split("/")[3]
    calls.append({"actor": actor, "input": json.loads(request.content)})
    data = {"apify~instagram-profile-scraper": INSTAGRAM, "clockworks~tiktok-profile-scraper": TIKTOK,
            "apify~facebook-posts-scraper": FACEBOOK}[actor]
    return httpx.Response(201, json=data)

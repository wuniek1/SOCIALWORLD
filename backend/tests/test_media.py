import io

from PIL import Image

MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 4000


def url(brand):
    return f"/api/brands/{brand['id']}/media"


def jpg(width=1600, height=900) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), "orange").save(buffer, "JPEG")
    return buffer.getvalue()


def upload(client, brand, name, content):
    return client.post(url(brand), files={"file": (name, content, "application/octet-stream")})


def test_image_gets_size_and_thumbnail(client, brand):
    asset = upload(client, brand, "Kawa w ogrodzie.JPG", jpg()).json()
    assert (asset["kind"], asset["width"], asset["height"]) == ("image", 1600, 900)
    assert "stored" not in asset
    thumb = client.get(f"{url(brand)}/{asset['id']}/thumb")
    assert Image.open(io.BytesIO(thumb.content)).size == (480, 270)
    original = client.get(f"{url(brand)}/{asset['id']}/file")
    assert original.headers["content-type"] == "image/jpeg"
    assert original.headers["x-content-type-options"] == "nosniff"


def test_video_streams_with_ranges_and_documents_download(client, brand):
    video = upload(client, brand, "rolka.mp4", MP4).json()
    assert video["kind"] == "video" and video["size"] == len(MP4)
    part = client.get(f"{url(brand)}/{video['id']}/file", headers={"Range": "bytes=0-99"})
    assert part.status_code == 206 and len(part.content) == 100
    assert client.get(f"{url(brand)}/{video['id']}/thumb").status_code == 404

    doc = upload(client, brand, "scenariusz.pdf", b"%PDF-1.7\n" + b"x" * 100).json()
    response = client.get(f"{url(brand)}/{doc['id']}/file")
    assert response.headers["content-disposition"].startswith("attachment")


def test_rejects_unknown_and_disguised_files(client, brand):
    assert "Obsługiwane" in upload(client, brand, "program.exe", b"MZ\x90").json()["detail"]
    assert "nie pasuje" in upload(client, brand, "film.mp4", b"MZ\x90\x00" * 10).json()["detail"]
    assert upload(client, brand, "zdjecie.png", b"\x89PNG to nie obraz").status_code == 422
    assert upload(client, brand, "pusty.txt", b"").status_code == 422
    folder = client.app.state.settings.data_dir / "brands" / brand["id"] / "media"
    assert not [p for p in folder.glob("*") if p.is_file()]


def test_tags_search_filter_and_delete(client, brand):
    photo = upload(client, brand, "ziarno.png", jpg(200, 200)).json()
    upload(client, brand, "rolka.mp4", MP4)
    updated = client.patch(f"{url(brand)}/{photo['id']}",
                           json={"description": "Ziarno z Etiopii", "tags": ["#Kawa", "kawa", "  Jasne   palenie "]}).json()
    assert updated["tags"] == ["kawa", "jasne palenie"]

    listing = client.get(url(brand)).json()
    assert {k["key"]: k["count"] for k in listing["kinds"]} == {"image": 1, "video": 1, "audio": 0, "document": 0}
    assert listing["total_size"] > 0 and listing["free_space"] > 0
    assert [a["filename"] for a in client.get(f"{url(brand)}?kind=video").json()["assets"]] == ["rolka.mp4"]
    assert [a["id"] for a in client.get(f"{url(brand)}?q=etiopii jasne").json()["assets"]] == [photo["id"]]

    assert client.delete(f"{url(brand)}/{photo['id']}").status_code == 204
    assert client.get(f"{url(brand)}/{photo['id']}/thumb").status_code == 404
    assert len(client.get(url(brand)).json()["assets"]) == 1


def test_other_brand_cannot_reach_asset(client, brand, brand_payload):
    asset = upload(client, brand, "rolka.mp4", MP4).json()
    other = client.post("/api/brands", json={**brand_payload, "name": "Inna"}).json()
    assert client.get(f"/api/brands/{other['id']}/media/{asset['id']}/file").status_code == 404

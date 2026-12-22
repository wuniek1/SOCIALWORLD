import io

import pytest
from PIL import Image
from pypdf import PdfReader
from sqlmodel import Session

from studio.models import Brand
from studio.services.prompts import system_prompt


def png(width=400, height=100) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGBA", (width, height), (31, 58, 46, 255)).save(buffer, "PNG")
    return buffer.getvalue()


def url(brand):
    return f"/api/brands/{brand['id']}/branding"


def test_logo_upload_is_normalized_to_png(client, brand):
    jpg = io.BytesIO()
    Image.new("RGB", (5000, 1000), "white").save(jpg, "JPEG")
    view = client.put(f"{url(brand)}/logos/main", files={"file": ("logo.jpg", jpg.getvalue(), "image/jpeg")}).json()
    assert [logo["present"] for logo in view["logos"]] == [True, False, False]
    stored = client.get(f"{url(brand)}/logos/main")
    assert stored.headers["content-type"] == "image/png"
    assert Image.open(io.BytesIO(stored.content)).size == (2000, 400)

    client.delete(f"{url(brand)}/logos/main")
    assert client.get(f"{url(brand)}/logos/main").status_code == 404


def test_logo_rejects_non_images(client, brand):
    response = client.put(f"{url(brand)}/logos/main", files={"file": ("logo.png", b"<svg></svg>", "image/png")})
    assert response.status_code == 422
    assert "PNG" in response.json()["detail"]
    assert client.put(f"{url(brand)}/logos/inne", files={"file": ("a.png", png(), "image/png")}).status_code == 422


def test_colors_and_fonts_reach_agents(client, brand):
    style = {"colors": {"primary": "#112233", "secondary": "#ffffff", "accent": "#ff8800"},
             "heading_font": "Fraunces", "body_font": "Inter"}
    view = client.put(url(brand), json=style).json()
    assert [f["name"] for f in view["fonts"]] == ["Fraunces", "Inter"]
    assert client.get(f"/api/brands/{brand['id']}").json()["colors"]["primary"] == "#112233"
    assert client.put(url(brand), json={**style, "body_font": "Comic Sans"}).status_code == 422
    assert client.put(url(brand), json={**style, "colors": {"primary": "red"}}).status_code == 422

    with Session(client.app.state.engine) as session:
        prompt = system_prompt(session, session.get(Brand, brand["id"]), "copywriter")
    assert "Fonty: nagłówki Fraunces, tekst Inter." in prompt
    assert "akcent #ff8800" in prompt


def test_own_font_file(client, brand):
    font = b"\x00\x01\x00\x00" + b"\x00" * 64
    view = client.put(f"{url(brand)}/fonts/heading", files={"file": ("Marka_Display-Bold.ttf", font, "font/ttf")}).json()
    heading = view["fonts"][0]
    assert (heading["name"], heading["own_file"]) == ("Marka Display Bold", True)
    folder = client.app.state.settings.data_dir / "brands" / brand["id"] / "branding"
    assert (folder / "font-heading.ttf").read_bytes() == font

    style = {"colors": {"primary": "#112233"}, "heading_font": "", "body_font": "Inter"}
    assert client.put(url(brand), json=style).json()["fonts"][0]["name"] == "Marka Display Bold"

    bad = client.put(f"{url(brand)}/fonts/heading", files={"file": ("x.ttf", b"PK\x03\x04zip", "font/ttf")})
    assert bad.status_code == 422
    view = client.delete(f"{url(brand)}/fonts/heading").json()
    assert view["fonts"][0] == {"role": "heading", "label": "Nagłówki", "name": "", "own_file": False}
    assert not (folder / "font-heading.ttf").exists()


def test_report_pdf_shows_logo(connect, brand, tmp_path):
    client = connect("anthropic")
    client.put(f"{url(brand)}/logos/main", files={"file": ("logo.png", png(), "image/png")})
    client.post(f"/api/brands/{brand['id']}/channels",
                json={"address": "https://www.instagram.com/kawa.mistrz/", "role": "competitor"})
    report = client.post(f"/api/brands/{brand['id']}/reports").json()
    path = tmp_path / "raport.pdf"
    path.write_bytes(client.get(f"/api/brands/{brand['id']}/reports/{report['id']}/pdf").content)
    assert PdfReader(path).pages[0].images


def test_visual_style_with_reference_images(client, brand):
    view = client.put(f"{url(brand)}/style-note", json={"note": "  Ciepłe, naturalne światło. Bez neonów.  "}).json()
    assert view["style"] == {"note": "Ciepłe, naturalne światło. Bez neonów.", "images": [], "max_images": 8}
    with Session(client.app.state.engine) as session:
        prompt = system_prompt(session, session.get(Brand, brand["id"]), "graphic_designer")
    assert "Styl wizualny (obowiązuje w każdej grafice i ujęciu wideo): Ciepłe, naturalne światło." in prompt

    for _ in range(8):
        view = client.post(f"{url(brand)}/style-images", files={"file": ("wzor.png", png(3000, 2000), "image/png")}).json()
    names = view["style"]["images"]
    assert len(names) == 8 and all(name.startswith("styl-") and name.endswith(".jpg") for name in names)
    stored = Image.open(io.BytesIO(client.get(f"{url(brand)}/style-images/{names[0]}").content))
    assert stored.format == "JPEG" and stored.size == (1536, 1024)
    full = client.post(f"{url(brand)}/style-images", files={"file": ("wzor.png", png(), "image/png")})
    assert full.status_code == 422 and "8 wzorców" in full.json()["detail"]
    assert client.post(f"{url(brand)}/style-images", files={"file": ("x.png", b"nie obraz", "image/png")}).status_code == 422
    assert client.get(f"{url(brand)}/style-images/..%2Fbrand.json").status_code == 404

    view = client.delete(f"{url(brand)}/style-images/{names[0]}").json()
    assert names[0] not in view["style"]["images"] and len(view["style"]["images"]) == 7


def test_tuning_changes_graphics_and_captions(client, brand):
    import io as _io

    from studio.catalog.design import Tuning
    from studio.services import graphics, montage

    view = client.get(url(brand)).json()
    assert view["tuning"] == Tuning().model_dump()
    assert client.put(f"{url(brand)}/tuning", json={**view["tuning"], "text_scale": 3}).status_code == 422
    tuned = {**view["tuning"], "text_scale": 1.2, "headline_case": "upper", "caption_scale": 1.2, "shade": 1.3}
    assert client.put(f"{url(brand)}/tuning", json=tuned).json()["tuning"]["headline_case"] == "upper"

    row = Brand(id="b", name="Kawa", niche="kawa", colors={"primary": "#1F3A2E", "accent": "#E0A84B"})
    buffer = _io.BytesIO()
    Image.new("RGB", (1024, 1536), (120, 90, 70)).save(buffer, "PNG")
    card = graphics.Card("Kawa na prezent", "Krótko.")
    plain = graphics.compose(buffer.getvalue(), (1080, 1350), card, row, {}, {}, "panel")
    bold = graphics.compose(buffer.getvalue(), (1080, 1350), card, row, {}, {}, "panel", Tuning(**tuned))
    assert plain != bold
    style = montage.caption_style("highlight", Tuning(caption_scale=1.2, caption_case="upper"))
    assert style.uppercase and style.size == pytest.approx(0.068 * 1.2)
    assert client.get(f"{url(brand)}/caption-preview/highlight").status_code == 200


def test_designer_proposes_a_style_that_is_applied_only_on_approval(connect, brand):
    client = connect("anthropic")
    proposal = client.post(f"{url(brand)}/proposal").json()
    assert (proposal["graphic_layout"], proposal["caption_style"], proposal["motion_style"]) == \
        ("editorial", "dynamic", "dynamic")
    assert proposal["tuning"]["text_scale"] == 1.3 and proposal["tuning"]["caption_case"] == "upper"
    assert proposal["tuning"]["shade"] == 1.0  # nieczytelna wartość zostaje domyślna
    assert proposal["model"] == "Claude" and proposal["reason"].startswith("Marka mówi odważnie")
    assert client.get(url(brand)).json()["graphic_layout"] == "panel"  # nic się nie zmieniło bez zatwierdzenia

    applied = client.put(f"{url(brand)}/design", json={key: proposal[key] for key in
                                                       ("graphic_layout", "caption_style", "motion_style", "tuning")})
    view = applied.json()
    assert (view["graphic_layout"], view["caption_style"], view["motion_style"]) == ("editorial", "dynamic", "dynamic")
    assert view["tuning"]["text_scale"] == 1.3
    costs = {p["key"]: p["spent"] for p in client.get("/api/costs").json()["purposes"]}
    assert costs["design_proposal"] > 0


def test_proposal_needs_a_model(client, brand):
    assert client.post(f"{url(brand)}/proposal").status_code == 409


def test_font_from_the_list_changes_graphics_and_captions(client, brand):
    def previews():
        return [client.get(f"{url(brand)}/{path}").content for path in ("layout-preview/panel", "caption-preview/highlight")]

    before = previews()
    client.put(url(brand), json={"colors": brand["colors"], "heading_font": "Playfair Display", "body_font": "Lora"})
    assert all(old != new for old, new in zip(before, previews(), strict=True))

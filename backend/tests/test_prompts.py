"""Standardy promptów i dane, które muszą dotrzeć do agentów i generatorów."""

import pytest
from pydantic import ValidationError
from sqlmodel import Session

from studio.catalog.agents import ADVISORS, AGENTS, AGENTS_BY_KEY, OWN_TASKS
from studio.catalog.standards import OWN_STANDARDS, REVIEW, STANDARDS, WRITING
from studio.models import AudienceSegment, Brand, MemoryEntry, ProductionItem, TeamMember, Topic, TopicRun
from studio.services import direction, prompt_check, samples, visual_prompts
from studio.services.production import draft_prompt
from studio.services.prompts import member_of, system_prompt
from tests import fake_claude, fake_openai


def test_every_role_has_a_standard():
    assert set(STANDARDS) == {agent.key for agent in AGENTS}
    assert set(OWN_STANDARDS) == set(OWN_TASKS)


def test_agent_gets_the_standard_of_its_task(client, brand):
    with Session(client.app.state.engine) as session:
        stored = session.get(Brand, brand["id"])
        session.add(TeamMember(brand_id=stored.id, agent_key="wlasny-prawnik", name="Prawnik", duty="Sprawdza prawo.",
                               task="check", instructions="Sprawdź regulaminy konkursów."))
        session.commit()
        assert WRITING in system_prompt(session, stored, "copywriter")
        own = system_prompt(session, stored, "wlasny-prawnik")
    assert REVIEW in own and WRITING not in own


def test_author_knows_topic_sources_and_main_audience(client, brand):
    with Session(client.app.state.engine) as session:
        run = TopicRun(brand_id=brand["id"])
        session.add(run)
        session.commit()
        topic = Topic(brand_id=brand["id"], run_id=run.id, title="Kofeina", summary="Badanie", why_now="Teraz",
                      category="badanie", score=80, score_parts={}, idea={}, verification="potwierdzony",
                      verification_note="Badanie istnieje.",
                      sources=[{"publisher": "Nauka", "title": "Kofeina i sen", "date": "16 grudnia", "url": "https://x.pl"}])
        session.add(topic)
        session.add(AudienceSegment(brand_id=brand["id"], name="Niewyspani", pains=["trzecia kawa nie działa"]))
        session.add(AudienceSegment(brand_id=brand["id"], name="Niezatwierdzeni", status="proposed", priority=1))
        session.commit()
        item = ProductionItem(brand_id=brand["id"], topic_id=topic.id, title="Kofeina", format="graphics",
                              platform="instagram", author="copywriter")
        prompt = draft_prompt(session, item)
        people = system_prompt(session, session.get(Brand, brand["id"]), "graphic_designer")
    assert "Nauka, „Kofeina i sen” (16 grudnia)" in prompt and "Badanie istnieje." in prompt
    assert "trzecia kawa nie działa" in people and "Niezatwierdzeni" not in people


def test_visual_prompts_keep_style_and_split_look_from_motion():
    described = visual_prompts.described("A mug on a table.", "35mm photograph")
    assert visual_prompts.split(described) == ("A mug on a table.", "35mm photograph")
    assert visual_prompts.in_style("A new mug.", "35mm photograph").endswith("Style: 35mm photograph")
    assert visual_prompts.in_style(described, "ink sketch") == described
    picture = visual_prompts.image(described, (1080, 1350), "the bottom is calm")
    assert "4:5 portrait" in picture and "the bottom is calm" in picture and visual_prompts.CLEAN in picture
    assert "headline" not in visual_prompts.image(described, (1080, 1350))
    assert "mug" not in visual_prompts.clip("A mug.", "Steam rises.", framed=True)
    assert visual_prompts.clip("A mug.", "", framed=True).startswith("A mug.")


def test_bans_are_binding_and_voice_is_only_a_starting_point(client, brand):
    with Session(client.app.state.engine) as session:
        for kind, text, source in (("rule", "Tak: mówimy na Ty", "brand_dna"), ("rule", "Unikaj: żargonu", "brand_dna"),
                                   ("rule", "Nie pokazujemy cen", "user"), ("insight", "Karuzele działają lepiej", "agent")):
            session.add(MemoryEntry(brand_id=brand["id"], kind=kind, text=text, source=source))
        session.commit()
        prompt = system_prompt(session, session.get(Brand, brand["id"]), "copywriter")
    hints, rules = prompt.split("## Pamięć marki: zasady i zakazy")
    assert "mówimy na Ty" in hints and "Karuzele działają lepiej" in hints
    assert "żargonu" in rules and "Nie pokazujemy cen" in rules and "mówimy na Ty" not in rules


@pytest.fixture
def carousel(connect, brand, monkeypatch):
    """Projekt z jedną grafiką i zapytania, które poszły do modeli."""
    monkeypatch.setitem(fake_claude.DRAFT, "slides", [{"headline": "Mielenie", "body": ""}])
    monkeypatch.setattr(fake_openai, "needs_verification", False)
    fake_claude.requests.clear()
    fake_openai.image_calls.clear()
    client = connect("anthropic", "openai")
    url = f"/api/brands/{brand['id']}/production"

    def make(title="Kwaśne espresso"):
        item = client.post(url, json={"title": title, "format": "graphics", "platform": "instagram"}).json()
        return client, f"{url}/{item['id']}"
    return make


def sent(tool: str) -> list[str]:
    return [body["messages"][0]["content"] for body in fake_claude.requests if body["tools"][0]["name"] == tool]


def test_one_direction_leads_text_and_picture(carousel):
    client, item = carousel()
    client.post(f"{item}/images")
    assert len(sent("zapisz_kierunek")) == 1  # raz na projekt, a nie osobno dla tekstu i obrazu
    for tool in ("zapisz_szkic", "zapisz_ocene", "zapisz_obrazy", "zapisz_poprawki_promptow"):
        assert "Młynek prowadzi dziennik pomyłek" in sent(tool)[0], tool


def test_next_material_learns_from_feedback_and_changes_the_look(carousel):
    client, item = carousel()
    client.post(f"{item}/revise", json={"feedback": "Mniej wykładu, więcej żartu"})
    carousel("Drugi temat")
    prompt = sent("zapisz_kierunek")[-1]
    assert "Mniej wykładu, więcej żartu" in prompt
    assert "Ten ma wyglądać inaczej: " + fake_claude.DIRECTION["look"] in prompt


def test_weak_picture_prompt_is_rewritten_before_it_is_paid_for(carousel, monkeypatch):
    better = "Hand grinder with a cracked lid on black slate, 18 g of light-roast beans spilled to the left"
    monkeypatch.setattr(fake_claude, "prompt_fixes", [{"number": 1, "gap": "Ogólnik.", "visual": better}])
    client, item = carousel()
    client.post(f"{item}/images")
    assert len(fake_openai.image_calls) == 1 and better in fake_openai.image_calls[0]["prompt"]
    assert "Warm coffee scene" not in fake_openai.image_calls[0]["prompt"]


def test_check_covers_motion_only_for_video():
    still = prompt_check._prompt("", "ink", [prompt_check.Shot("A mug")], [""], "bottom")
    moving = prompt_check._prompt("", "ink", [prompt_check.Shot("A mug", "Steam rises")], [""], "bottom")
    assert "7. Ruch" in moving and "motion: Steam rises" in moving and "motion" not in still


def test_rejected_idea_cannot_be_chosen():
    form = {**fake_claude.DIRECTION, "chosen": 2}
    with pytest.raises(ValidationError, match="zmyślony"):
        direction.Direction.model_validate(form)
    assert direction.Direction.model_validate({**form, "chosen": 0}).idea  # nowy pomysł, gdy żaden nie przeszedł


def test_brand_way_of_telling_is_found_once_and_owner_can_switch_it_off(carousel, brand):
    client, _ = carousel()
    carousel("Drugi temat")
    assert len(sent("zapisz_sposob_opowiadania")) == 1
    ways = [entry for entry in client.get(f"/api/brands/{brand['id']}/memory").json() if entry["kind"] == "way"]
    assert {entry["text"] for entry in ways} == set(fake_claude.WAYS["ways"])

    def hints():
        with Session(client.app.state.engine) as session:
            return system_prompt(session, session.get(Brand, brand["id"]), "graphic_designer").split("## Twoje skille")[0]

    assert "Głos zabierają u nich narzędzia" in hints()
    for entry in ways:
        client.patch(f"/api/brands/{brand['id']}/memory/{entry['id']}", json={"status": "off"})
    carousel("Trzeci temat")
    assert len(sent("zapisz_sposob_opowiadania")) == 1 and "Głos zabierają u nich narzędzia" not in hints()


def test_next_material_must_not_repeat_the_structure(carousel):
    carousel()
    carousel("Drugi temat")
    for tool in ("zapisz_pomysly", "zapisz_kierunek"):
        first, second = sent(tool)
        assert fake_claude.DIRECTION["skeleton"] not in first and fake_claude.DIRECTION["skeleton"] in second


def test_older_project_has_no_direction_yet():
    assert direction.text(ProductionItem(brand_id="b", title="T", format="graphics", platform="instagram")) == ""


def test_every_role_works_or_advises():
    working = {"producer", "strategist", "trend_analyst", "performance_analyst", "brand_guardian", "quality_control"}
    assert working | set(ADVISORS) | {key for keys in ADVISORS.values() for key in keys} == {agent.key for agent in AGENTS}


def test_photographer_note_reaches_the_graphic_designer(client, brand):
    with Session(client.app.state.engine) as session:
        base = AGENTS_BY_KEY["photographer"].instructions
        member = member_of(session, brand["id"], "photographer")
        member.instructions = f"{base}\n\nW tej marce: fotografuj tylko z żabiej perspektywy."
        session.add(member)
        session.commit()
        stored = session.get(Brand, brand["id"])
        designer, writer = (system_prompt(session, stored, key) for key in ("graphic_designer", "copywriter"))
        assert "Fotograf AI: W tej marce: fotografuj tylko z żabiej perspektywy." in designer
        assert base not in designer and "żabiej" not in writer
        member.enabled = False
        session.add(member)
        session.commit()
        assert "żabiej" not in system_prompt(session, stored, "graphic_designer")


def test_simple_idea_survives_and_repeating_one_loses_only_to_an_equally_good_one():
    simple = {"number": 1, "message": "Najpierw podlej, potem przesadź.", "gives": "wie, od czego zacząć", "repeats": True}
    other = {**simple, "number": 2, "repeats": False}
    form = {**fake_claude.DIRECTION, "chosen": 1}
    assert direction.Direction.model_validate({**form, "verdicts": [simple, {**other, "message": ""}]}).chosen == 1
    with pytest.raises(ValidationError, match="powtarza"):
        direction.Direction.model_validate({**form, "verdicts": [simple, other]})


def test_owner_samples_teach_writers_but_are_not_brand_rules(carousel, brand):
    client, item = carousel()
    memory = f"/api/brands/{brand['id']}/memory"
    client.post(memory, json={"kind": "liked", "text": "Zamknięte do piątku. Mama ma urodziny.", "reason": "Po ludzku."})
    disliked = client.post(memory, json={"kind": "disliked", "text": "Kawa to podróż."}).json()
    client.put(f"{item}/content", json={**fake_claude.DRAFT, "caption": "Mielimy grubiej, bo tak wychodzi."})
    client.post(f"{item}/approve")
    fake_claude.requests.clear()
    carousel("Drugi temat")
    for tool in ("zapisz_pomysly", "zapisz_szkic"):
        prompt = sent(tool)[-1]
        assert "Mama ma urodziny.” Powód: Po ludzku." in prompt and "Mielimy grubiej" in prompt, tool
    assert sum("Kawa to podróż" in prompt for prompt in sent("zapisz_ocene")) == 1  # tylko Strażnik marki ocenia język
    client.patch(f"{memory}/{disliked['id']}", json={"status": "off"})
    with Session(client.app.state.engine) as session:
        assert "Mama ma urodziny" not in system_prompt(session, session.get(Brand, brand["id"]), "copywriter")
        assert "Kawa to podróż" not in samples.text(session, brand["id"])


MOTIFS = ("mercedes", "samoch", "felg", "wheel", " car ", "golden hour", "złota godzina", "złotej godzin", "low sun", "85mm", "85 mm", "kaizen", "wymówk",
          "magazine quality", "wędk", "żeglar", "sailing", "fishing")


@pytest.mark.parametrize("niche", ["Gabinet logopedyczny dla dzieci", "Biuro rachunkowe dla rolników",
                                   "Pracownia ceramiki", "Wspinaczka na sztucznej ściance"])
def test_no_favourite_example_leaks_into_other_brands(carousel, client, brand, brand_payload, niche):
    """Ulubione materiały właściciela Studia uczą zasad. Ich motywy nie mogą trafiać do poleceń innych marek."""
    client.put(f"/api/brands/{brand['id']}", json={**brand_payload, "niche": niche})
    connected, item = carousel()
    connected.post(f"{item}/images")
    prompts = "\n".join(str(request) for request in fake_claude.requests).lower()
    prompts += "\n".join(call["prompt"] for call in fake_openai.image_calls).lower()
    assert niche.lower() in prompts
    assert [motif for motif in MOTIFS if motif in prompts] == []

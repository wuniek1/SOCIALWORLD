"""Standardy promptów i dane, które muszą dotrzeć do agentów i generatorów."""

from sqlmodel import Session

from studio.catalog.agents import AGENTS, OWN_TASKS
from studio.catalog.standards import OWN_STANDARDS, REVIEW, STANDARDS, WRITING
from studio.models import AudienceSegment, Brand, ProductionItem, TeamMember, Topic, TopicRun
from studio.services import visual_prompts
from studio.services.production import draft_prompt
from studio.services.prompts import system_prompt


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
    assert "Nauka, „Kofeina i sen” (16 grudnia)" in prompt and "Badanie istnieje." in prompt
    assert "trzecia kawa nie działa" in prompt and "Niezatwierdzeni" not in prompt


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

"""Publikacja przez Zernio: zgoda → wysłanie plików → termin u Zernio → adres posta i wyniki.

Bez kliknięcia zgody nic nie wychodzi. Zgoda obejmuje jeden materiał, jedno konto i jeden termin; jej treść zostaje
przy publikacji. Każda wysyłka ma stały znacznik (externalId), więc ponowienie najpierw sprawdza, czy post już jest
w Zernio, i nie publikuje go drugi raz.
"""

from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal

from pydantic import BaseModel
from sqlmodel import Session, col, select, update

from studio.models import Brand, Channel, ProductionItem, Publication, new_id, now
from studio.services import graphics, notifications, video
from studio.services.credentials import connected_secret
from studio.services.jobs import JobContext, aware, is_stale, launch
from studio.services.publishing import IN_DELIVERY, PublishingError, caption_text, own_accounts, place
from studio.services.zernio import ZernioClient, ZernioError

NEEDS_MEDIA = {"instagram", "tiktok", "youtube"}
METRICS_EVERY = timedelta(hours=6)
METRICS_DAYS = 30
METRICS = ("views", "likes", "comments", "shares", "saves")
NOT_CONNECTED = "Podłącz Zernio w Integracjach, żeby publikować ze Studia."


class Consent(BaseModel):
    """Na co zgadza się użytkownik. TikTok wymaga świadomego wyboru widoczności i interakcji, bez wartości domyślnych."""

    when: Literal["now", "scheduled"]
    ai_label: bool = True
    visibility: Literal["public", "unlisted", "private"] = "public"  # YouTube
    made_for_kids: bool = False  # YouTube
    privacy: str = ""  # TikTok
    comments: bool = False
    duet: bool = False
    stitch: bool = False
    commercial: Literal["none", "brand_organic", "brand_content"] = "none"


def client_for(session: Session, box, http) -> ZernioClient:
    key = connected_secret(session, box, "zernio")
    if key is None:
        raise PublishingError(NOT_CONNECTED)
    return ZernioClient(key, http)


def account_for(session: Session, publication: Publication) -> Channel | None:
    """Połączone konto, na które idzie materiał: wskazane w planie albo jedyne połączone konto marki w serwisie."""
    connected = [c for c in own_accounts(session, publication.brand_id, publication.platform) if c.zernio_id]
    if publication.channel_id:
        return next((c for c in connected if c.id == publication.channel_id), None)
    return connected[0] if len(connected) == 1 else None


def media_files(session: Session, data_dir: Path, item: ProductionItem) -> list[Path]:
    """Gotowe pliki materiału: rolka albo grafiki w kolejności slajdów."""
    if item.format in video.VIDEO_FORMATS:
        current = video.video_of(session, item.id)
        paths = [video.folder(data_dir, item) / current.video_file] if current and current.video_file else []
    else:
        base = graphics.folder(data_dir, item)
        paths = [base / image.image for image in graphics.images_of(session, item.id) if image.image]
    return [path for path in paths if path.is_file()]


def _is_video(files: list[Path]) -> bool:
    return any(path.suffix == ".mp4" for path in files)


def _ready(session: Session, data_dir: Path, publication: Publication) -> tuple[Channel, ProductionItem, list[Path]]:
    if publication.status != "planned" or publication.delivery in IN_DELIVERY:
        raise PublishingError("Ten materiał jest już opublikowany albo zlecony.")
    account = account_for(session, publication)
    if account is None:
        raise PublishingError("Połącz konto do publikacji w Moich kontach, a przy kilku kontach wskaż jedno w planie.")
    item = session.get(ProductionItem, publication.item_id)
    files = media_files(session, data_dir, item)
    if not files and (publication.platform in NEEDS_MEDIA or item.format in video.VIDEO_FORMATS):
        raise PublishingError("Materiał nie ma jeszcze gotowej grafiki ani wideo. Przygotuj je w Wave Studio.")
    if publication.platform == "youtube" and not _is_video(files):
        raise PublishingError("YouTube przyjmuje tylko wideo.")
    return account, item, files


def _media_urls(session: Session, publication: Publication, item: ProductionItem) -> list[str]:
    base = f"/api/brands/{publication.brand_id}/production/{item.id}"
    if item.format in video.VIDEO_FORMATS:
        return [f"{base}/video/file"]
    return [f"{base}/images/{image.id}" for image in graphics.images_of(session, item.id) if image.image]


def _is_tiktok_draft(publication: Publication, photo: bool, ai_label: bool) -> bool:
    """TikTok nie przyjmuje wprost zdjęć oznaczonych jako AI: idą do skrzynki w aplikacji i tam się je publikuje."""
    return publication.platform == "tiktok" and photo and ai_label


def _remote_account(session: Session, client: ZernioClient, account: Channel) -> dict:
    """Konto w Zernio tuż przed publikacją: nadal zalogowane i z profilu tej marki. Klucz przyjmuje posty na każde
    konto, także innych marek, więc przynależność sprawdza Studio."""
    remote, brand = client.account(account.zernio_id), session.get(Brand, account.brand_id)
    if remote["profileId"] != client.profile(brand.id, brand.name):
        raise PublishingError("To konto nie należy do tej marki. Połącz je ponownie w Moich kontach.")
    if remote["status"] != "connected":
        raise PublishingError("Serwis wylogował to konto. Połącz je ponownie w Moich kontach.")
    return remote


def preview(session: Session, data_dir: Path, publication: Publication, client: ZernioClient) -> dict:
    """Co dokładnie wyjdzie i na jakie konto: do pokazania przed zgodą."""
    account, item, files = _ready(session, data_dir, publication)
    photo = not _is_video(files)
    remote = _remote_account(session, client, account)
    return {"account": remote.get("displayName") or remote["username"], "username": remote["username"],
            "caption": caption_text(item), "kind": "photo" if photo else "video", "media": _media_urls(session, publication, item),
            "tiktok_privacy": client.tiktok_privacy(account.zernio_id, photo) if publication.platform == "tiktok" else [],
            "can_schedule": aware(publication.scheduled_at) > now()}


def start(context: JobContext, session: Session, publication: Publication, consent: Consent) -> None:
    """Zapisuje zgodę i rusza z wysyłką w tle."""
    _, _, files = _ready(session, context.data_dir, publication)
    if connected_secret(session, context.box, "zernio") is None:
        raise PublishingError(NOT_CONNECTED)
    if consent.when == "scheduled" and aware(publication.scheduled_at) <= now():
        raise PublishingError("Termin już minął. Opublikuj teraz albo zmień termin.")
    draft = _is_tiktok_draft(publication, not _is_video(files), consent.ai_label)
    if publication.platform == "tiktok" and not draft and not consent.privacy:
        raise PublishingError("Wybierz, kto zobaczy post na TikToku.")
    if consent.commercial == "brand_content" and consent.privacy == "SELF_ONLY":
        raise PublishingError("TikTok nie pozwala ukryć płatnej współpracy. Wybierz inną widoczność.")
    key = publication.remote_key if publication.delivery == "failed" else new_id()
    claimed = session.exec(update(Publication).where(  # jednym zapisem, więc podwójne kliknięcie nie wyśle dwa razy
        Publication.id == publication.id, col(Publication.delivery).not_in(IN_DELIVERY)).values(
        delivery="sending", delivery_error="", delivery_options={**consent.model_dump(), "draft": draft},
        remote_key=key, sent_at=now()))
    session.commit()
    if not claimed.rowcount:
        raise PublishingError("Ten materiał jest już zlecony.")
    launch(context, _send, publication.id)


def _platform_options(publication: Publication, item: ProductionItem) -> dict:
    options = publication.delivery_options
    ai = options["ai_label"]
    if publication.platform == "instagram":
        return {"isAiGenerated": ai}
    if publication.platform == "facebook":
        return {"isAiGenerated": ai, **({"contentType": "reel"} if item.format == "short_video" else {})}
    if publication.platform == "youtube":
        return {"title": item.title[:100], "visibility": options["visibility"], "containsSyntheticMedia": ai,
                "madeForKids": options["made_for_kids"]}
    if publication.platform == "tiktok" and options["draft"]:
        return {"draft": True}
    if publication.platform == "tiktok":
        photo = item.format not in video.VIDEO_FORMATS
        return {"privacyLevel": options["privacy"], "allowComment": options["comments"],
                "commercialContentType": options["commercial"], "contentPreviewConfirmed": True,
                "expressConsentGiven": True,
                **({"description": caption_text(item)} if photo else
                   {"allowDuet": options["duet"], "allowStitch": options["stitch"], "videoMadeWithAi": ai})}
    return {}


def _send(context: JobContext, publication_id: int) -> None:
    with Session(context.engine) as session, context.http() as http:
        publication = session.get(Publication, publication_id)
        try:
            client = client_for(session, context.box, http)
            post = _existing(client, publication)
            if post is None:
                post = _create(session, context.data_dir, publication, client)
            publication.remote_id, publication.delivery = post["id"], "waiting"
        except (ZernioError, PublishingError) as error:
            _failed(session, publication, str(error))
        except Exception:
            _failed(session, publication, "Nie udało się przygotować materiału do wysyłki. Spróbuj ponownie.")
            raise
        finally:
            session.add(publication)
            session.commit()


def _existing(client: ZernioClient, publication: Publication) -> dict | None:
    """Post z poprzedniej próby. Nieudany znika z Zernio, żeby wysłać materiał od nowa; każdy inny zostaje."""
    post = client.find_post(publication.remote_key)
    if post and post["status"] in ("failed", "cancelled", "draft"):
        client.delete_post(post["id"])
        return None
    return post


def _create(session: Session, data_dir: Path, publication: Publication, client: ZernioClient) -> dict:
    account = account_for(session, publication)
    if account is None:
        raise PublishingError("Konto zostało odłączone. Połącz je ponownie w Moich kontach.")
    _remote_account(session, client, account)
    item = session.get(ProductionItem, publication.item_id)
    files = media_files(session, data_dir, item)
    options = publication.delivery_options
    timing = {"publishNow": True} if options["when"] == "now" else \
        {"scheduledFor": aware(publication.scheduled_at).isoformat()}
    body = {"content": caption_text(item), "externalId": publication.remote_key, **timing,
            "mediaItems": [{"type": "video" if path.suffix == ".mp4" else "image", "url": client.upload(path)}
                           for path in files],
            "platforms": [{"platform": publication.platform, "accountId": account.zernio_id,
                           "platformOptions": _platform_options(publication, item)}]}
    try:
        return client.create_post(body)
    except ZernioError as error:
        post = client.find_post(body["externalId"]) if error.uncertain else None
        if post is None:
            raise
        return post


def _link(publication: Publication) -> str:
    return f"/marka/{publication.brand_id}/publikacja"


def _title(session: Session, publication: Publication) -> str:
    return session.get(ProductionItem, publication.item_id).title


def _failed(session: Session, publication: Publication, message: str) -> None:
    publication.delivery, publication.delivery_error = "failed", message
    notifications.notify(session, publication.brand_id, "publishing", f"Nie opublikowano: {_title(session, publication)}",
                         message, _link(publication), tone="error")


def cancel(session: Session, publication: Publication, client: ZernioClient) -> None:
    """Wycofuje zlecenie, zanim wyjdzie do serwisu."""
    if publication.delivery == "sending":
        raise PublishingError("Pliki są właśnie wysyłane. Wycofasz zlecenie za chwilę.")
    if publication.delivery != "waiting":
        raise PublishingError("Ten materiał nie czeka na publikację w Zernio.")
    try:
        if client.post(publication.remote_id)["status"] != "scheduled":
            raise PublishingError("Za późno na wycofanie: Zernio już publikuje ten materiał.")
        client.delete_post(publication.remote_id)
    except ZernioError as error:
        if not error.missing:
            raise
    publication.delivery, publication.delivery_error, publication.remote_id = "", "", ""
    session.add(publication)
    session.commit()


# --- stan zleceń i wyniki (harmonogram) ---------------------------------------------------------------------


def check(context: JobContext, moment: datetime) -> None:
    """Co minutę: czy zlecone posty wyszły. Co kilka godzin: wyniki postów z ostatnich 30 dni."""
    with Session(context.engine) as session, context.http() as http:
        sent = session.exec(select(Publication).where(col(Publication.delivery).in_(IN_DELIVERY))).all()
        try:
            client = client_for(session, context.box, http)
        except PublishingError as error:
            for publication in sent:
                publication.delivery_error = str(error)
                session.add(publication)
            session.commit()
            return
        _check_sent(session, client, sent, moment)
        _refresh_metrics(session, client, moment)


def _check_sent(session: Session, client: ZernioClient, sent: list[Publication], moment: datetime) -> None:
    for publication in sent:
        try:
            publication.delivery_error = ""
            if publication.delivery == "sending":
                if is_stale(publication.sent_at):
                    _resume(session, client, publication)
            elif publication.delivery_options["when"] == "now" or aware(publication.scheduled_at) <= moment:
                _settle(session, publication, client.post(publication.remote_id))
        except ZernioError as error:
            if error.missing:
                _failed(session, publication, "Tego posta nie ma już w Zernio. Zleć publikację ponownie.")
            else:
                publication.delivery_error = str(error)  # następne sprawdzenie za minutę
        session.add(publication)
        session.commit()


def _resume(session: Session, client: ZernioClient, publication: Publication) -> None:
    """Studio zamknięto w trakcie wysyłki: post albo zdążył powstać, albo trzeba go zlecić od nowa."""
    post = client.find_post(publication.remote_key)
    if post:
        publication.remote_id, publication.delivery = post["id"], "waiting"
    else:
        _failed(session, publication, "Studio zostało zamknięte w trakcie wysyłki. Zleć publikację ponownie.")


def _settle(session: Session, publication: Publication, post: dict) -> None:
    target = post["platforms"][0]
    if target["status"] == "published" and publication.delivery_options["draft"]:
        publication.delivery = "draft"
        notifications.notify(session, publication.brand_id, "publishing",
                             f"Dokończ w TikToku: {_title(session, publication)}",
                             "Szkic czeka w skrzynce TikToka. Opublikuj go tam, a potem wklej adres posta.",
                             _link(publication))
    elif target["status"] == "published":
        url = target.get("platformPostUrl") or ""
        publication.status, publication.delivery = "published", ""
        publication.post_url = url if url.startswith("https://") else ""
        publication.published_at = datetime.fromisoformat(target["publishedAt"]) if target.get("publishedAt") else now()
        notifications.notify(session, publication.brand_id, "publishing",
                             f"Opublikowano: {_title(session, publication)}", place(session, publication),
                             _link(publication))
    elif target["status"] in ("failed", "cancelled"):
        reason = (target.get("error") or {}).get("message", "")
        _failed(session, publication, f"Serwis odrzucił post{': ' + reason[:300] if reason else '.'}")


def _refresh_metrics(session: Session, client: ZernioClient, moment: datetime) -> None:
    rows = session.exec(select(Publication).where(Publication.status == "published", Publication.remote_id != "")).all()
    due = [p for p in rows if aware(p.published_at) > moment - timedelta(days=METRICS_DAYS)
           and (p.metrics_at is None or aware(p.metrics_at) < moment - METRICS_EVERY)][:100]
    if not due:
        return
    try:
        fresh = client.metrics([p.remote_id for p in due])
    except ZernioError:
        return
    for publication in due:
        found = fresh.get(publication.remote_id, {})
        publication.metrics = {**publication.metrics, **{key: found[key] for key in METRICS if key in found}}
        publication.metrics_at = moment
        session.add(publication)
    session.commit()


# --- łączenie kont ------------------------------------------------------------------------------------------


def link(session: Session, channel: Channel, account: dict) -> None:
    channel.zernio_id, channel.zernio_name = account["id"], account.get("displayName") or account["username"]
    session.add(channel)
    session.commit()


def free_accounts(session: Session, client: ZernioClient, brand: Brand, platform: str) -> list[dict]:
    """Konta tego serwisu z profilu marki w Zernio, których nie używa żadne konto w Studiu."""
    used = set(session.exec(select(Channel.zernio_id).where(Channel.zernio_id != "")).all())
    return [{"id": a["id"], "name": a.get("displayName") or a["username"], "username": a["username"]}
            for a in client.accounts(client.profile(brand.id, brand.name), platform) if a["id"] not in used]


def login(client: ZernioClient, brand: Brand, channel: Channel, studio_url: str) -> dict:
    profile = client.profile(brand.id, brand.name)
    connection = client.login(channel.platform, profile, f"{studio_url}/marka/{brand.id}/konta")
    return {"id": connection["id"], "url": connection["authUrl"]}


def own_login(client: ZernioClient, brand: Brand, channel: Channel, connection_id: str) -> dict:
    """Logowanie rozpoczęte dla tej marki i serwisu. Pod jednym kluczem są też logowania innych marek."""
    connection = client.connection(connection_id)
    if connection["platform"] != channel.platform or connection["profileId"] != client.profile(brand.id, brand.name):
        raise PublishingError("To logowanie dotyczy innego konta. Zacznij łączenie od nowa.")
    return connection


def login_state(session: Session, client: ZernioClient, channel: Channel, connection: dict) -> dict:
    """Stan logowania; udane od razu łączy konto ze Studiem."""
    if connection["status"] == "connected":
        link(session, channel, client.account(connection["accountIds"][0]))
    return {"status": connection["status"], "error": (connection.get("error") or {}).get("message", ""),
            "options": [{"id": o["id"], "name": o["name"], "kind": o["kind"]} for o in connection.get("options") or []]}


def disconnect(session: Session, client: ZernioClient, channel: Channel) -> None:
    """Odłącza konto w Studiu i w Zernio (tam każde połączone konto kosztuje)."""
    waiting = session.exec(select(Publication).where(Publication.brand_id == channel.brand_id,
                                                     Publication.platform == channel.platform,
                                                     col(Publication.delivery).in_(IN_DELIVERY))).all()
    if any(p.channel_id in (None, channel.id) for p in waiting):
        raise PublishingError("Na to konto czeka zlecona publikacja. Najpierw wycofaj ją w High Tide.")
    shared = session.exec(select(Channel.id).where(Channel.zernio_id == channel.zernio_id, Channel.id != channel.id)).first()
    if shared is None:
        try:
            client.disconnect(channel.zernio_id)
        except ZernioError as error:
            if not error.missing:
                raise
    channel.zernio_id = channel.zernio_name = ""
    session.add(channel)
    session.commit()

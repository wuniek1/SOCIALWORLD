"""Raport z Analizy w tle: Łowca trendów pracuje kilka minut, a ekran sprawdza stan raportu."""

from sqlmodel import Session, select

from studio.models import Brand, ChangeLog, Report, now
from studio.services import analysis_report, branding, costs, diagnostics, notifications, pdf
from studio.services.claude import ClaudeClient, ClaudeError
from studio.services.credentials import connected_secret
from studio.services.jobs import STOPPED, JobContext, JobError, is_stale, launch


def running(session: Session, brand_id: str) -> Report | None:
    report = session.exec(select(Report).where(Report.brand_id == brand_id, Report.status == "running")).first()
    if report and is_stale(report.created_at):
        report.status, report.error = "failed", STOPPED
        session.add(report)
        session.commit()
        return None
    return report


def start(context: JobContext, brand_id: str) -> Report:
    """Szybkie sprawdzenia od razu (klucz, budżet, dane), właściwa praca w tle.

    JobError: brak klucza albo raport już powstaje. ReportError: brak danych do analizy.
    """
    with Session(context.engine) as session:
        if connected_secret(session, context.box, "anthropic") is None:
            raise JobError("Podłącz Claude w Integracjach, żeby Łowca trendów mógł przygotować raport.")
        if running(session, brand_id):
            raise JobError("Raport już powstaje. Poczekaj na wynik.")
        costs.ensure_budget(session, brand_id)
        brand = session.get(Brand, brand_id)
        analysis_report.check_ready(session, brand)
        report = Report(brand_id=brand_id, title=f"Raport z analizy · {now().astimezone():%d.%m.%Y}", status="running")
        session.add(report)
        session.commit()
        session.refresh(report)
    launch(context, execute, report.id)
    return report


def execute(context: JobContext, report_id: int) -> None:
    with Session(context.engine) as session, context.http() as http:
        report = session.get(Report, report_id)
        brand = session.get(Brand, report.brand_id)
        claude = ClaudeClient(connected_secret(session, context.box, "anthropic"), http)
        try:
            content, data = analysis_report.write(session, brand, claude, context.log_dir)
        except analysis_report.ReportError as error:
            report.status, report.error = "failed", str(error)
        except ClaudeError as error:
            diagnostics.save(context.log_dir, "raport", error.diagnostics)
            report.status, report.error = "failed", f"{error} Szczegóły zapisano w folderze data/logs."
        else:
            finished = now().astimezone()
            report.title = f"Raport z analizy · {finished:%d.%m.%Y}"
            report.content = {**content.model_dump(), "data": data}
            report.pdf_file = f"reports/{brand.id}-{report.id}.pdf"
            pdf.render(context.data_dir / report.pdf_file, brand, content, data, finished,
                       logo=branding.logo_path(context.data_dir, brand.id, "main"))
            report.status, report.created_at = "done", now()
            session.add(ChangeLog(brand_id=brand.id, area="reports", summary=report.title))
        link = f"/marka/{brand.id}/analiza?widok=raporty"
        if report.status == "done":
            notifications.notify(session, brand.id, "report", f"Raport gotowy: {brand.name}",
                                 content.summary[:200], link)
        else:
            notifications.notify(session, brand.id, "report", f"Raport nie powstał: {brand.name}", report.error, link,
                                 "error")
        session.add(report)
        session.commit()

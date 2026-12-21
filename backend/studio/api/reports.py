"""Raporty z Analizy: przygotowanie przez Łowcę trendów, lista, podgląd i PDF."""

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import FileResponse
from sqlmodel import select

from studio.api.deps import BrandDep, SessionDep
from studio.models import Report
from studio.services import report_jobs
from studio.services.analysis_report import ReportError
from studio.services.jobs import JobError

router = APIRouter(prefix="/api/brands/{brand_id}/reports", tags=["reports"])


def _summary(report: Report) -> dict:
    return {"id": report.id, "title": report.title, "created_at": report.created_at, "status": report.status,
            "error": report.error, "summary": report.content.get("summary", "")}


def _report(session: SessionDep, brand_id: str, report_id: int) -> Report:
    report = session.get(Report, report_id)
    if report is None or report.brand_id != brand_id:
        raise HTTPException(404, "Nie znaleziono raportu.")
    return report


@router.get("")
def list_reports(brand: BrandDep, session: SessionDep) -> list[dict]:
    report_jobs.running(session, brand.id)
    reports = session.exec(select(Report).where(Report.brand_id == brand.id).order_by(Report.created_at.desc())).all()
    return [_summary(report) for report in reports]


@router.post("", status_code=status.HTTP_202_ACCEPTED)
def create_report(brand: BrandDep, session: SessionDep, request: Request) -> dict:
    try:
        report = report_jobs.start(request.app.state.jobs, brand.id)
    except JobError as error:
        raise HTTPException(409, str(error)) from error
    except ReportError as error:
        raise HTTPException(422, str(error)) from error
    return _summary(session.get(Report, report.id))


@router.get("/{report_id}")
def read_report(report_id: int, brand: BrandDep, session: SessionDep) -> dict:
    """Treść raportu do przeczytania w aplikacji, bez danych źródłowych, z których powstał."""
    report = _report(session, brand.id, report_id)
    if report.status != "done":
        raise HTTPException(409, "Raport nie jest jeszcze gotowy.")
    return {key: value for key, value in report.content.items() if key != "data"}


@router.get("/{report_id}/pdf")
def download(report_id: int, brand: BrandDep, session: SessionDep, request: Request) -> FileResponse:
    report = _report(session, brand.id, report_id)
    path = request.app.state.settings.data_dir / report.pdf_file
    if not report.pdf_file or not path.is_file():
        raise HTTPException(404, "Plik PDF nie istnieje. Przygotuj raport ponownie.")
    return FileResponse(path, media_type="application/pdf",
                        filename=f"{brand.name} - raport {report.title.rsplit(' ', 1)[-1]}.pdf")


@router.delete("/{report_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_report(report_id: int, brand: BrandDep, session: SessionDep, request: Request) -> None:
    report = _report(session, brand.id, report_id)
    if report.pdf_file:
        (request.app.state.settings.data_dir / report.pdf_file).unlink(missing_ok=True)
    session.delete(report)
    session.commit()

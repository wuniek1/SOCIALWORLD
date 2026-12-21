"""Raporty z Analizy: przygotowanie przez Łowcę trendów, lista, podgląd i PDF."""

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import FileResponse
from sqlmodel import select

from studio.api.deps import BrandDep, SecretBoxDep, SessionDep, connected_secret
from studio.models import ChangeLog, Report, now
from studio.services import analysis_report, diagnostics, pdf
from studio.services.claude import ClaudeClient, ClaudeError

router = APIRouter(prefix="/api/brands/{brand_id}/reports", tags=["reports"])


def _summary(report: Report) -> dict:
    return {"id": report.id, "title": report.title, "created_at": report.created_at,
            "summary": report.content.get("summary", "")}


def _report(session: SessionDep, brand_id: str, report_id: int) -> Report:
    report = session.get(Report, report_id)
    if report is None or report.brand_id != brand_id:
        raise HTTPException(404, "Nie znaleziono raportu.")
    return report


@router.get("")
def list_reports(brand: BrandDep, session: SessionDep) -> list[dict]:
    reports = session.exec(select(Report).where(Report.brand_id == brand.id).order_by(Report.created_at.desc())).all()
    return [_summary(report) for report in reports]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_report(brand: BrandDep, session: SessionDep, request: Request, box: SecretBoxDep) -> dict:
    key = connected_secret(session, box, "anthropic")
    if key is None:
        raise HTTPException(409, "Podłącz Claude w Integracjach, żeby Łowca trendów mógł przygotować raport.")
    try:
        with request.app.state.http() as http:
            content, data = analysis_report.write(session, brand, ClaudeClient(key, http),
                                                  request.app.state.settings.data_dir / "logs")
    except analysis_report.ReportError as error:
        session.commit()
        raise HTTPException(422, str(error)) from error
    except ClaudeError as error:
        session.commit()
        diagnostics.save(request.app.state.settings.data_dir / "logs", "raport", error.diagnostics)
        raise HTTPException(422, f"{error} Szczegóły zapisano w folderze data/logs.") from error

    created = now()
    local = created.astimezone()
    report = Report(brand_id=brand.id, title=f"Raport z analizy · {local:%d.%m.%Y}",
                    content={**content.model_dump(), "data": data}, created_at=created)
    session.add(report)
    session.flush()
    report.pdf_file = f"reports/{brand.id}-{report.id}.pdf"
    pdf.render(request.app.state.settings.data_dir / report.pdf_file, brand, content, data, local)
    session.add(ChangeLog(brand_id=brand.id, area="reports", summary=report.title))
    session.commit()
    session.refresh(report)
    return report.model_dump()


@router.get("/{report_id}")
def get_report(report_id: int, brand: BrandDep, session: SessionDep) -> Report:
    return _report(session, brand.id, report_id)


@router.get("/{report_id}/pdf")
def download(report_id: int, brand: BrandDep, session: SessionDep, request: Request) -> FileResponse:
    report = _report(session, brand.id, report_id)
    path = request.app.state.settings.data_dir / report.pdf_file
    if not path.exists():
        raise HTTPException(404, "Plik PDF nie istnieje. Przygotuj raport ponownie.")
    return FileResponse(path, media_type="application/pdf",
                        filename=f"{brand.name} - raport {report.title.rsplit(' ', 1)[-1]}.pdf")


@router.delete("/{report_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_report(report_id: int, brand: BrandDep, session: SessionDep, request: Request) -> None:
    report = _report(session, brand.id, report_id)
    (request.app.state.settings.data_dir / report.pdf_file).unlink(missing_ok=True)
    session.delete(report)
    session.commit()

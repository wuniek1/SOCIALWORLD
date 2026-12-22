import { useEffect, useState } from "react";
import { api } from "../api";
import { formatDate } from "../format";
import { useLoad } from "../useLoad";
import type { ReportSummary } from "../types";
import { Icon } from "./Icon";
import { ReportDrawer } from "./ReportDrawer";
import { Badge, Button, ConfirmButton, ErrorNotice, Hint, Loading } from "./ui";

export function ReportsPanel({ brandId, canWrite }: { brandId: string; canWrite: boolean }) {
  const { data: reports, error, reload } = useLoad(() => api.reports(brandId), [brandId]);
  const [actionError, setActionError] = useState("");
  const [opened, setOpened] = useState<ReportSummary | null>(null);
  const working = reports?.some((report) => report.status === "running") ?? false;

  useEffect(() => {
    if (!working) return;
    const timer = window.setInterval(reload, 4000);
    return () => window.clearInterval(timer);
  }, [working, reload]);

  async function act(action: () => Promise<unknown>) {
    setActionError("");
    try {
      await action();
      await reload();
    } catch (e) {
      setActionError((e as Error).message);
    }
  }

  if (error) return <ErrorNotice message={error} />;
  if (!reports) return <Loading />;

  return (
    <section>
      <div className="section-head">
        <div className="title-row">
          <h2>Raporty z analizy</h2>
          <Hint>
            <p>Łowca trendów przejrzy sieć i Twoją konkurencję: tematy i wydarzenia z linkami do źródeł, trendy, wnioski
              i gotowe pomysły. Raport przeczytasz tutaj albo pobierzesz jako PDF.</p>
          </Hint>
        </div>
        {canWrite && (
          <Button disabled={working} onClick={() => act(() => api.createReport(brandId))}>
            {working ? "Raport powstaje…" : "Przygotuj raport"}
          </Button>
        )}
      </div>
      {working && <p className="notice notice-info">Raport będzie gotowy za kilka minut. Dostaniesz powiadomienie, możesz przejść dalej.</p>}
      {actionError && <ErrorNotice message={actionError} />}
      {reports.length === 0 && <p className="empty">Nie ma jeszcze raportów. Pierwszy pokaże, o czym mówi Twoja konkurencja i co z tego zrobić.</p>}
      {reports.length > 0 && (
        <ul className="row-list">
          {reports.map((report) => (
            <li key={report.id}>
              <span className="date-tile" aria-hidden>
                <strong>{new Date(report.created_at).getDate()}</strong>
                {new Date(report.created_at).toLocaleDateString("pl-PL", { month: "short" })}
              </span>
              <div className="row-main">
                {report.status === "done"
                  ? <button type="button" className="row-open" onClick={() => setOpened(report)}>{report.title}</button>
                  : <strong>{report.title}</strong>}
                {report.status === "done" && <span className="muted small clamp-1">{report.summary}</span>}
                {report.status === "failed" && <span className="status-error small">{report.error}</span>}
              </div>
              {report.status === "running" && <Badge>W przygotowaniu</Badge>}
              {report.status !== "running" && (
                <span className="row-actions">
                  {report.status === "done" && (
                    <>
                      <Button variant="secondary" onClick={() => setOpened(report)}>Zobacz</Button>
                      <a className="icon-button" href={api.reportPdfUrl(brandId, report.id)} title="Pobierz PDF"
                        aria-label={`Pobierz PDF: ${report.title}`}><Icon name="download" size={17} /></a>
                    </>
                  )}
                  <ConfirmButton label="Usuń" question={`Usunąć raport z ${formatDate(report.created_at)}?`}
                    onConfirm={() => act(() => api.deleteReport(brandId, report.id))} />
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
      {opened && <ReportDrawer brandId={brandId} report={opened} onClose={() => setOpened(null)} />}
    </section>
  );
}

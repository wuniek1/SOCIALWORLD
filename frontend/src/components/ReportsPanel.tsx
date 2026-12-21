import { useEffect, useState } from "react";
import { api } from "../api";
import { formatDateTime } from "../format";
import { useLoad } from "../useLoad";
import { Button, ErrorNotice, Loading } from "./ui";

export function ReportsPanel({ brandId, canWrite }: { brandId: string; canWrite: boolean }) {
  const { data: reports, error, reload } = useLoad(() => api.reports(brandId), [brandId]);
  const [actionError, setActionError] = useState("");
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
    <section className="card reports">
      <div className="section-head">
        <div>
          <h2>Raport z analizy</h2>
          <p className="field-hint">
            Łowca trendów przejrzy sieć i Twoją konkurencję: tematy i wydarzenia z linkami do źródeł, trendy,
            wnioski i gotowe pomysły na materiały. Wynik dostaniesz jako PDF.
          </p>
        </div>
        {canWrite && (
          <Button disabled={working} onClick={() => act(() => api.createReport(brandId))}>
            {working ? "Raport powstaje…" : "Przygotuj raport"}
          </Button>
        )}
      </div>
      {working && (
        <p className="notice notice-info">
          Łowca trendów przeszukuje sieć i pisze raport. To potrwa kilka minut. Możesz w tym czasie przejść do innych
          ekranów: gdy raport będzie gotowy, dostaniesz powiadomienie.
        </p>
      )}
      {actionError && <ErrorNotice message={actionError} />}
      {reports.length === 0 ? (
        <p className="muted">Nie ma jeszcze raportów.</p>
      ) : (
        <ul className="report-list">
          {reports.map((report) => (
            <li key={report.id}>
              <div className="agent-main">
                <strong>{report.title}</strong>
                {report.status === "done" && <span>{report.summary}</span>}
                {report.status === "running" && <span className="muted">W przygotowaniu…</span>}
                {report.status === "failed" && <span className="status-error">{report.error}</span>}
                {report.status === "done" && <span className="muted">Przygotowano {formatDateTime(report.created_at)}</span>}
              </div>
              {report.status !== "running" && (
                <div className="candidate-actions">
                  {report.status === "done" && (
                    <a className="button button-secondary" href={api.reportPdfUrl(brandId, report.id)}>Pobierz PDF</a>
                  )}
                  <Button variant="quiet" onClick={() => act(() => api.deleteReport(brandId, report.id))}>Usuń</Button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

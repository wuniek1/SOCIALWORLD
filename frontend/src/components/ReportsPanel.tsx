import { useState } from "react";
import { api } from "../api";
import { formatDateTime } from "../format";
import { useLoad } from "../useLoad";
import { Button, ErrorNotice, Loading } from "./ui";

export function ReportsPanel({ brandId, canWrite }: { brandId: string; canWrite: boolean }) {
  const { data: reports, error, reload } = useLoad(() => api.reports(brandId), [brandId]);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState("");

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
          <Button disabled={busy} onClick={async () => { setBusy(true); await act(() => api.createReport(brandId)); setBusy(false); }}>
            {busy ? "Przygotowuję raport…" : "Przygotuj raport"}
          </Button>
        )}
      </div>
      {busy && <p className="notice notice-info">Łowca trendów przeszukuje sieć i pisze raport. To potrwa 1–2 minuty.</p>}
      {actionError && <ErrorNotice message={actionError} />}
      {reports.length === 0 ? (
        <p className="muted">Nie ma jeszcze raportów.</p>
      ) : (
        <ul className="report-list">
          {reports.map((report) => (
            <li key={report.id}>
              <div className="agent-main">
                <strong>{report.title}</strong>
                <span>{report.summary}</span>
                <span className="muted">Przygotowano {formatDateTime(report.created_at)}</span>
              </div>
              <div className="candidate-actions">
                <a className="button button-secondary" href={api.reportPdfUrl(brandId, report.id)}>Pobierz PDF</a>
                <Button variant="quiet" onClick={() => act(() => api.deleteReport(brandId, report.id))}>Usuń</Button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

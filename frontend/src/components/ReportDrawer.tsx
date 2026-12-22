import { useState } from "react";
import { api } from "../api";
import { formatDate } from "../format";
import { useLoad } from "../useLoad";
import type { ReportContent, ReportSummary } from "../types";
import { Bar } from "./charts";
import { Badge, Drawer, ErrorNotice, Loading, Tabs } from "./ui";

type View = "skrot" | "trendy" | "tematy" | "pomysly" | "konkurencja";
const MOMENTUM: Record<ReportContent["trends"][number]["momentum"], string> = { rośnie: "↑ rośnie", szczyt: "→ szczyt", słabnie: "↓ słabnie" };

/** Raport do przeczytania w aplikacji: najpierw skrót, reszta w zakładkach, szczegóły po rozwinięciu. */
export function ReportDrawer({ brandId, report, onClose }: { brandId: string; report: ReportSummary; onClose: () => void }) {
  const { data, error } = useLoad(() => api.report(brandId, report.id), [brandId, report.id]);
  const [view, setView] = useState<View>("skrot");

  return (
    <Drawer wide label={report.title} title="Raport z analizy" kicker={formatDate(report.created_at)} onClose={onClose}
      footer={<a className="button button-secondary" href={api.reportPdfUrl(brandId, report.id)}>Pobierz PDF</a>}>
      {error && <ErrorNotice message={error} />}
      {!data && !error && <Loading />}
      {data && (
        <>
          <Tabs label="Części raportu" value={view} onChange={setView} tabs={[
            ["skrot", "W skrócie"], ["trendy", "Trendy", data.trends.length], ["tematy", "Tematy", data.topics.length],
            ["pomysly", "Pomysły", data.ideas.length], ["konkurencja", "Konkurencja", data.competitors.length],
          ]} />
          {view === "skrot" && <Overview data={data} />}
          {view === "trendy" && data.trends.map((trend) => (
            <details key={trend.name} className="fold">
              <summary>
                <strong>{trend.name}</strong>
                <span className="muted small">{MOMENTUM[trend.momentum]}</span>
                <Bar value={trend.fit} />
              </summary>
              <p>{trend.description}</p>
              <p><strong>Jak użyć:</strong> {trend.how_to_use}</p>
              {trend.evidence.length > 0 && <ul>{trend.evidence.map((item) => <li key={item}>{item}</li>)}</ul>}
              {trend.links.map((link) => <p key={link}><a href={link} target="_blank" rel="noreferrer">{link.split("/")[2]}</a></p>)}
            </details>
          ))}
          {view === "trendy" && <p className="muted small">Pasek pokazuje dopasowanie do marki (0–100).</p>}
          {view === "tematy" && data.topics.map((topic) => (
            <details key={topic.url + topic.title} className="fold">
              <summary><strong>{topic.title}</strong><span className="muted small">{topic.source}, {topic.date}</span></summary>
              <p>{topic.facts}</p>
              <p><strong>Pomysł:</strong> {topic.idea}</p>
              <p className="muted small">Zasięg: {topic.reach}. <a href={topic.url} target="_blank" rel="noreferrer">Otwórz źródło</a></p>
            </details>
          ))}
          {view === "pomysly" && (
            <ul className="idea-grid">
              {data.ideas.map((idea) => (
                <li key={idea.title}>
                  <span className="muted small">{idea.format} · {idea.platform}</span>
                  <strong>{idea.title}</strong>
                  <span>„{idea.hook}”</span>
                </li>
              ))}
            </ul>
          )}
          {view === "konkurencja" && (
            <>
              {data.competitors.map((item) => (
                <details key={item.platform + item.name} className="fold">
                  <summary><strong>{item.name}</strong><span className="muted small">{item.platform}</span></summary>
                  <p><strong>Mocna strona:</strong> {item.strength}</p>
                  <p><strong>Lekcja dla Ciebie:</strong> {item.lesson}</p>
                </details>
              ))}
              {data.gaps.length > 0 && <><h3>Luki, które możesz zająć</h3><ul>{data.gaps.map((gap) => <li key={gap}>{gap}</li>)}</ul></>}
            </>
          )}
        </>
      )}
    </Drawer>
  );
}

function Overview({ data }: { data: ReportContent }) {
  return (
    <>
      <div className="highlight">
        <p className="kicker">Trend dnia</p>
        <p>{data.trend_of_day}</p>
      </div>
      <p>{data.summary}</p>
      <h3>Następne kroki</h3>
      <ol className="steps-list">{data.next_steps.map((step) => <li key={step}>{step}</li>)}</ol>
      <h3>Wnioski</h3>
      {data.findings.map((finding) => (
        <details key={finding.title} className="fold"><summary><strong>{finding.title}</strong></summary><p>{finding.detail}</p></details>
      ))}
      {data.formats.length > 0 && (
        <>
          <h3>Formaty, które działają</h3>
          {data.formats.map((tip) => <p key={tip.format}><Badge>{tip.format}</Badge> {tip.why}</p>)}
        </>
      )}
      {data.reminders.map((text) => <p key={text} className="notice notice-warn">{text}</p>)}
    </>
  );
}

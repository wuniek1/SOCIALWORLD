import { useEffect, useState } from "react";
import { Link, useOutletContext } from "react-router-dom";
import { api } from "../api";
import type { BrandContext } from "../components/Layout";
import { Wave } from "../components/Wave";
import { WeekCalendar } from "../components/WeekCalendar";
import { ErrorNotice, Loading } from "../components/ui";
import { mondayOf } from "../live";
import type { BrandOverview } from "../types";
import { useLoad } from "../useLoad";

const dayMonth = new Intl.DateTimeFormat("pl-PL", { day: "numeric", month: "long" });

function weekLabel(monday: string): string {
  const [year, month, day] = monday.split("-").map(Number);
  const start = new Date(year, month - 1, day);
  const end = new Date(year, month - 1, day + 6);
  return start.getMonth() === end.getMonth()
    ? `${start.getDate()}–${dayMonth.format(end)}`
    : `${dayMonth.format(start)} – ${dayMonth.format(end)}`;
}

function Attention({ overview }: { overview: BrandOverview }) {
  const names = new Map(overview.wave.map((step) => [step.key, step.name]));
  const decision = overview.waiting[0];
  const problem = overview.errors[0];
  const next = overview.wave.find((step) => step.state === "todo");
  if (decision) {
    return (
      <section className="attention">
        <p className="kicker">Czeka na Ciebie · {names.get(decision.module)}</p>
        <h2 className="clamp-2" title={decision.title}>{decision.title}</h2>
        {decision.detail && <p className="clamp-2" title={decision.detail}>{decision.detail}</p>}
        <Link to={decision.link} className="button button-dark">Przejdź →</Link>
        {overview.waiting.length > 1 && <p className="attention-more">I jeszcze {overview.waiting.length - 1} do decyzji – są w kalendarzu i pod Ctrl K.</p>}
      </section>
    );
  }
  if (problem) {
    return (
      <section className="attention attention-error">
        <p className="kicker">Do naprawy · {names.get(problem.module)}</p>
        <h2 className="clamp-2" title={problem.title}>{problem.title}</h2>
        {problem.detail && <p className="clamp-2" title={problem.detail}>{problem.detail}</p>}
        <Link to={problem.link} className="button button-dark">Sprawdź →</Link>
      </section>
    );
  }
  if (next) {
    return (
      <section className="attention">
        <p className="kicker">Następny krok · {next.name}</p>
        <h2>{next.detail}</h2>
        <Link to={next.link} className="button button-dark">Otwórz {next.name} →</Link>
      </section>
    );
  }
  return (
    <section className="attention">
      <p className="kicker">Fala gotowa</p>
      <h2>Wszystkie kroki tej fali są zrobione.</h2>
      <p>Sprawdź wyniki publikacji i zacznij kolejną falę od nowych tematów.</p>
      <Link to={overview.wave[4].link} className="button button-dark">Wyniki w High Tide →</Link>
    </section>
  );
}

function Background({ overview }: { overview: BrandOverview }) {
  const names = new Map(overview.wave.map((step) => [step.key, step.name]));
  return (
    <section className="background card" aria-labelledby="background-title">
      <h2 id="background-title">W tle pracuje{overview.running.length ? ` · ${overview.running.length}` : ""}</h2>
      {overview.running.length === 0 && <p className="muted">Teraz nic nie pracuje w tle.</p>}
      <ul className="flow-list">
        {overview.running.map((entry) => (
          <li key={`${entry.link}-${entry.detail}`}>
            <Link to={entry.link}><strong className="clamp-2" title={entry.title}>{entry.title}</strong></Link>
            <span className="muted clamp-2" title={entry.detail}>{names.get(entry.module)} · {entry.detail}</span>
          </li>
        ))}
        {overview.errors.map((entry) => (
          <li key={`${entry.link}-${entry.title}`} className="flow-error">
            <Link to={entry.link}><strong className="clamp-2" title={entry.title}>! {entry.title}</strong></Link>
            <span className="muted clamp-2" title={entry.detail}>{names.get(entry.module)}{entry.detail ? ` · ${entry.detail}` : ""}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function FlowPage() {
  const { brand, overview: current, pulse, refreshOverview } = useOutletContext<BrandContext>();
  const [shift, setShift] = useState(0);
  const today = new Date();
  const monday = mondayOf(new Date(today.getFullYear(), today.getMonth(), today.getDate() + shift * 7));
  const other = useLoad(() => (shift ? api.overview(brand.id, monday) : Promise.resolve(null)), [brand.id, monday]);

  useEffect(() => {
    if (shift && pulse) other.reload();
  }, [pulse]);

  const overview = shift ? other.data : current;
  if (other.error) return <ErrorNotice message={other.error} />;
  if (!overview) return <Loading />;

  return (
    <div className="flow">
      <header className="flow-head">
        <div>
          <p className="kicker">Przypływ · {brand.name}</p>
          <h1>Twoja fala · {weekLabel(monday)}</h1>
        </div>
        <div className="row" role="group" aria-label="Tydzień">
          <button type="button" className="button button-quiet" onClick={() => setShift(shift - 1)} aria-label="Poprzedni tydzień">←</button>
          <button type="button" className="button button-secondary" onClick={() => setShift(0)} disabled={shift === 0}>Ten tydzień</button>
          <button type="button" className="button button-quiet" onClick={() => setShift(shift + 1)} aria-label="Następny tydzień">→</button>
        </div>
      </header>
      {shift === 0 && <Wave steps={overview.wave} />}
      {shift === 0 && (
        <div className="flow-row">
          <Attention overview={overview} />
          <Background overview={overview} />
        </div>
      )}
      <WeekCalendar monday={overview.week} events={overview.calendar} onMove={async (publication, when) => {
        await api.reschedulePublication(brand.id, publication, when.toISOString());
        await (shift ? other.reload() : refreshOverview());
      }} />
    </div>
  );
}

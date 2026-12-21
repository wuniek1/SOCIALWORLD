import { useEffect, useState, type FormEvent } from "react";
import { Link, useOutletContext } from "react-router-dom";
import { api } from "../api";
import type { BrandContext } from "../components/Layout";
import { Badge, Button, ErrorNotice, Field, Loading, PageHeader, Toggle } from "../components/ui";
import { formatDateTime, WEEKDAYS } from "../format";
import { useLoad } from "../useLoad";
import type { Topic, TopicRun, TopicSettings, TopicStatus } from "../types";

const VIEWS: [TopicStatus, string][] = [
  ["new", "Nowe"], ["saved", "Zapisane"], ["production", "Do produkcji"], ["dismissed", "Odrzucone"],
];
const VERIFICATION: Record<Topic["verification"], { label: string; tone: "ok" | "warn" | "error" | "neutral" }> = {
  potwierdzony: { label: "GPT: potwierdzony", tone: "ok" },
  częściowo: { label: "GPT: częściowo", tone: "warn" },
  niepotwierdzony: { label: "GPT: niepotwierdzony", tone: "error" },
  "brak weryfikacji": { label: "Bez weryfikacji", tone: "neutral" },
};
const PARTS: [keyof Topic["score_parts"], string][] = [
  ["momentum", "Tempo"], ["fit", "Dopasowanie"], ["reach", "Zasięg"], ["freshness", "Świeżość"],
];

export function TopicsPage() {
  const { brand, reload: reloadBrand } = useOutletContext<BrandContext>();
  const { data, setData, error, reload } = useLoad(
    () => Promise.all([api.topics(brand.id), api.latestTopicRun(brand.id), api.integrations()]),
    [brand.id],
  );
  const [view, setView] = useState<TopicStatus>("new");
  const [actionError, setActionError] = useState("");
  const run = data?.[1];

  useEffect(() => {
    if (run?.status !== "running") return;
    const timer = window.setInterval(async () => {
      const latest = await api.latestTopicRun(brand.id).catch(() => null);
      if (latest?.status !== "running") reload();
    }, 4000);
    return () => window.clearInterval(timer);
  }, [run?.status, brand.id, reload]);

  if (error) return <ErrorNotice message={error} />;
  if (!data) return <Loading />;
  const [topics, , integrations] = data;
  const connected = (provider: string) => integrations.find((item) => item.provider === provider)?.status === "connected";

  async function start() {
    setActionError("");
    try {
      const started = await api.runTopics(brand.id);
      setData([topics, started, integrations]);
    } catch (e) {
      setActionError((e as Error).message);
    }
  }

  async function move(topic: Topic, status: TopicStatus) {
    setActionError("");
    try {
      const updated = await api.setTopicStatus(brand.id, topic.id, status);
      setData([topics.map((t) => (t.id === updated.id ? updated : t)), run ?? null, integrations]);
      await reloadBrand();
    } catch (e) {
      setActionError((e as Error).message);
    }
  }

  const shown = topics.filter((topic) => topic.status === view);
  const running = run?.status === "running";

  return (
    <>
      <PageHeader kicker="03 · Tematy" title="Amber Finder"
        lead="Gorące tematy i analiza rynku. Łowca trendów (Claude) szuka w sieci, GPT sprawdza źródła, a wynik 0–100 pokazuje, co warto robić teraz."
        action={connected("anthropic") && (
          <Button onClick={start} disabled={running}>{running ? "Szukam tematów…" : "Szukaj teraz"}</Button>
        )} />

      {!connected("anthropic") && (
        <p className="notice notice-warn">Podłącz Claude w <Link to="/ustawienia">Integracjach</Link>, żeby szukać tematów.</p>
      )}
      {connected("anthropic") && !connected("openai") && (
        <p className="notice notice-info">
          Podłącz OpenAI w <Link to="/ustawienia">Integracjach</Link>, żeby GPT sprawdzał źródła każdego tematu.
        </p>
      )}
      {actionError && <ErrorNotice message={actionError} />}
      <RunStatus run={run ?? null} />
      <ScheduleSettings brandId={brand.id} />

      <div className="tabs" role="tablist" aria-label="Tematy">
        {VIEWS.map(([key, label]) => (
          <button key={key} role="tab" aria-selected={view === key} className={`tab ${view === key ? "tab-active" : ""}`}
            onClick={() => setView(key)}>
            {label} ({topics.filter((t) => t.status === key).length})
          </button>
        ))}
      </div>

      {shown.length === 0 && (
        <p className="muted">{view === "new" ? "Brak nowych tematów. Kliknij „Szukaj teraz” albo poczekaj na cotygodniowy przegląd." : "Pusto."}</p>
      )}
      <div className="topic-list">
        {shown.map((topic) => <TopicCard key={topic.id} topic={topic} onMove={(status) => move(topic, status)} />)}
      </div>
    </>
  );
}

function RunStatus({ run }: { run: TopicRun | null }) {
  if (!run) return null;
  if (run.status === "running") {
    return <p className="notice notice-info">Łowca trendów przeszukuje sieć, a GPT sprawdza źródła. To potrwa 2–4 minuty.</p>;
  }
  return (
    <section className="card market">
      <p className="kicker">
        {run.trigger === "schedule" ? "Zaplanowany przegląd" : "Przegląd"} z {formatDateTime(run.finished_at ?? run.started_at)}
      </p>
      {run.status === "failed" && <ErrorNotice message={run.error} />}
      {run.market_summary && <><h2>Rynek teraz</h2><p>{run.market_summary}</p></>}
      {run.notes.map((note) => <p key={note} className="muted">{note}</p>)}
    </section>
  );
}

function ScheduleSettings({ brandId }: { brandId: string }) {
  const { data, setData } = useLoad(() => api.topicSettings(brandId), [brandId]);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");
  if (!data) return null;
  const set = (change: Partial<TopicSettings>) => { setData({ ...data, ...change }); setSaved(false); };

  async function save(event: FormEvent) {
    event.preventDefault();
    setError("");
    try {
      setData(await api.saveTopicSettings(brandId, data!));
      setSaved(true);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <details className="more-options card">
      <summary>Przegląd tematów: {data.weekly ? `co tydzień, ${WEEKDAYS[data.weekday]} o ${data.time}` : "tylko ręcznie"}</summary>
      <form onSubmit={save} noValidate>
        <div className="row">
          <Toggle label="Przegląd raz w tygodniu" checked={data.weekly} onChange={(weekly) => set({ weekly })} />
          <label className="field">
            <span className="field-label">Dzień</span>
            <select value={data.weekday} disabled={!data.weekly} onChange={(e) => set({ weekday: Number(e.target.value) })}>
              {WEEKDAYS.map((day, index) => <option key={day} value={index}>{day}</option>)}
            </select>
          </label>
          <label className="field time-field">
            <span className="field-label">Godzina</span>
            <input type="time" value={data.time} disabled={!data.weekly} onChange={(e) => set({ time: e.target.value })} />
          </label>
        </div>
        <Field label="Na czym się skupić? (opcjonalnie)" value={data.focus} onChange={(focus) => set({ focus })}
          maxLength={300} hint="Domyślnie Łowca szuka w niszy marki." placeholder="np. prezenty świąteczne, zdrowie, nowe ekspresy" />
        <p className="field-hint">
          Przegląd ruszy, gdy Studio jest włączone o tej godzinie albo później tego dnia. Raz w tygodniu wystarcza,
          a każdy przegląd kosztuje (research w sieci i weryfikacja źródeł). Zawsze możesz też uruchomić go ręcznie.
        </p>
        {error && <ErrorNotice message={error} />}
        <div className="row">
          <Button type="submit">Zapisz</Button>
          {saved && <span className="muted">Zapisano.</span>}
        </div>
      </form>
    </details>
  );
}

function TopicCard({ topic, onMove }: { topic: Topic; onMove: (status: TopicStatus) => void }) {
  const verification = VERIFICATION[topic.verification];
  const tone = topic.score >= 70 ? "high" : topic.score >= 45 ? "mid" : "low";
  return (
    <article className="card topic">
      <div className={`topic-score score-${tone}`} aria-label={`Wynik ${topic.score} na 100`}>
        <strong>{topic.score}</strong><span>/100</span>
      </div>
      <div className="topic-body">
        <p className="topic-meta">
          <Badge>{topic.category}</Badge> <Badge tone={verification.tone}>{verification.label}</Badge>
        </p>
        <h3>{topic.title}</h3>
        <p>{topic.summary}</p>
        {topic.why_now && <p><strong>Dlaczego teraz:</strong> {topic.why_now}</p>}
        <div className="idea">
          <span className="field-label">Pomysł: {topic.idea.format} · {topic.idea.platform}</span>
          <span>„{topic.idea.hook}”</span>
        </div>
        <ul className="sources">
          {topic.sources.map((source) => (
            <li key={source.url}>
              <a href={source.url} target="_blank" rel="noreferrer">{source.publisher}: {source.title}</a>
              <span className="muted"> · {source.date}</span>
            </li>
          ))}
        </ul>
        {topic.verification_note && <p className="muted">{topic.verification_note}</p>}
        <p className="score-parts muted">
          {PARTS.map(([key, label]) => `${label} ${topic.score_parts[key]}`).join(" · ")}
        </p>
        <div className="row">
          {topic.status !== "production" && <Button onClick={() => onMove("production")}>Do produkcji</Button>}
          {topic.status !== "saved" && <Button variant="secondary" onClick={() => onMove("saved")}>Zapisz</Button>}
          {topic.status !== "dismissed" && <Button variant="quiet" onClick={() => onMove("dismissed")}>Odrzuć</Button>}
          {topic.status !== "new" && <Button variant="quiet" onClick={() => onMove("new")}>Przywróć do nowych</Button>}
        </div>
      </div>
    </article>
  );
}

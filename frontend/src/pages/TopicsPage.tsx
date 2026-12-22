import { useEffect, useState, type FormEvent } from "react";
import { Link, useOutletContext } from "react-router-dom";
import { api } from "../api";
import { useCatalog } from "../catalog";
import { Bar, ScoreRing } from "../components/charts";
import { Icon } from "../components/Icon";
import type { BrandContext } from "../components/Layout";
import { PlatformMark } from "../components/PlatformMark";
import { TopicMap } from "../components/TopicMap";
import { Badge, Button, Drawer, ErrorNotice, Field, IconButton, Loading, PageHeader, Popover, Tabs, Toggle } from "../components/ui";
import { formatDateTime, WEEKDAYS } from "../format";
import { useLoad } from "../useLoad";
import type { Topic, TopicRun, TopicSettings, TopicStatus } from "../types";

const VIEWS: [TopicStatus, string][] = [
  ["new", "Nowe"], ["saved", "Zapisane"], ["production", "Do produkcji"], ["dismissed", "Odrzucone"],
];
const VERIFICATION: Record<Topic["verification"], { label: string; tone: "ok" | "warn" | "error" | "neutral" }> = {
  potwierdzony: { label: "✓ Potwierdzony", tone: "ok" },
  częściowo: { label: "Częściowo", tone: "warn" },
  niepotwierdzony: { label: "! Niepotwierdzony", tone: "error" },
  "brak weryfikacji": { label: "Bez weryfikacji", tone: "neutral" },
};
const PARTS: [keyof Topic["score_parts"], string][] = [
  ["momentum", "Tempo"], ["fit", "Dopasowanie"], ["reach", "Zasięg"], ["freshness", "Świeżość"],
];

type Move = (topic: Topic, status: TopicStatus) => Promise<void>;

export function TopicsPage() {
  const { brand, reload: reloadBrand } = useOutletContext<BrandContext>();
  const { data, setData, error, reload } = useLoad(
    () => Promise.all([api.topics(brand.id), api.latestTopicRun(brand.id), api.integrations()]),
    [brand.id],
  );
  const [view, setView] = useState<TopicStatus>("new");
  const [layout, setLayout] = useState<"list" | "map">("list");
  const [opened, setOpened] = useState<number | null>(null);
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

  const shown = topics.filter((topic) => topic.status === view).sort((a, b) => b.score - a.score);
  const position = shown.findIndex((topic) => topic.id === opened);
  const running = run?.status === "running";
  const best = view === "new" ? shown[0] : undefined;
  const listed = best ? shown.slice(1) : shown;

  const move: Move = async (topic, status) => {
    setActionError("");
    try {
      const updated = await api.setTopicStatus(brand.id, topic.id, status);
      // Po decyzji w panelu od razu pokazujemy następny temat z listy.
      if (opened === topic.id) setOpened((shown[position + 1] ?? shown[position - 1])?.id ?? null);
      setData([topics.map((t) => (t.id === updated.id ? updated : t)), run ?? null, integrations]);
      await reloadBrand();
    } catch (e) {
      setActionError((e as Error).message);
    }
  };

  return (
    <>
      <PageHeader kicker="03 · Tematy" title="Amber Finder" lead="Tematy z szansą na zasięg. Wybierz, co robimy teraz."
        meta={<ScheduleSettings brandId={brand.id} />}
        action={connected("anthropic") && (
          <Button onClick={start} disabled={running}>{running ? "Szukam tematów…" : "Szukaj teraz"}</Button>
        )} />

      {!connected("anthropic") && (
        <p className="notice notice-warn">Podłącz Claude w <Link to="../ustawienia">Integracjach</Link>, żeby szukać tematów.</p>
      )}
      {connected("anthropic") && !connected("openai") && (
        <p className="notice notice-info">
          Podłącz OpenAI w <Link to="../ustawienia">Integracjach</Link>, żeby GPT sprawdzał źródła każdego tematu.
        </p>
      )}
      {actionError && <ErrorNotice message={actionError} />}
      {best && <TopicOfTheDay topic={best} onMove={move} onOpen={() => setOpened(best.id)} />}
      <Market run={run ?? null} />

      <Tabs label="Tematy" value={view} onChange={(key) => { setView(key); setOpened(null); }}
        tabs={VIEWS.map(([key, label]) => [key, label, topics.filter((t) => t.status === key).length] as const)}>
        <span className="segmented" role="group" aria-label="Widok">
          <button type="button" aria-pressed={layout === "list"} onClick={() => setLayout("list")}><Icon name="list" size={16} /> Lista</button>
          <button type="button" aria-pressed={layout === "map"} onClick={() => setLayout("map")}><Icon name="map" size={16} /> Mapa</button>
        </span>
      </Tabs>

      {shown.length === 0 && (
        <p className="empty">{view === "new" ? "Nie ma nowych tematów. Kliknij „Szukaj teraz” albo poczekaj na cotygodniowy przegląd." : "Na razie pusto."}</p>
      )}
      {shown.length > 0 && layout === "map" && <TopicMap topics={shown} onOpen={setOpened} />}
      {listed.length > 0 && layout === "list" && <TopicTable topics={listed} onMove={move} onOpen={setOpened} />}

      {position >= 0 && (
        <TopicDrawer topic={shown[position]} onMove={move} onClose={() => setOpened(null)}
          onPrevious={position > 0 ? () => setOpened(shown[position - 1].id) : undefined}
          onNext={position < shown.length - 1 ? () => setOpened(shown[position + 1].id) : undefined} />
      )}
    </>
  );
}

function TopicOfTheDay({ topic, onMove, onOpen }: { topic: Topic; onMove: Move; onOpen: () => void }) {
  return (
    <section className="topic-day">
      <ScoreRing score={topic.score} size={76} />
      <div>
        <p className="kicker">Temat dnia</p>
        <h2 className="clamp-2" title={topic.title}>{topic.title}</h2>
        <p className="clamp-1">{topic.why_now || topic.summary}</p>
      </div>
      <div className="row">
        <button type="button" className="button button-dark" onClick={() => onMove(topic, "production")}>Do produkcji →</button>
        <Button variant="quiet" onClick={onOpen}>Zobacz</Button>
      </div>
    </section>
  );
}

/** Podsumowanie rynku z ostatniego przeglądu: jedna linijka, całość po rozwinięciu. */
function Market({ run }: { run: TopicRun | null }) {
  if (!run) return null;
  if (run.status === "running") {
    return <p className="notice notice-info">Łowca trendów przeszukuje sieć, a GPT sprawdza źródła. To potrwa 2–4 minuty.</p>;
  }
  if (run.status === "failed") return <ErrorNotice message={run.error} />;
  if (!run.market_summary) return null;
  return (
    <details className="fold market">
      <summary><strong>Rynek teraz</strong><span className="muted clamp-1">{run.market_summary}</span></summary>
      <p>{run.market_summary}</p>
      {run.notes.map((note) => <p key={note} className="muted">{note}</p>)}
      <p className="muted small">
        {run.trigger === "schedule" ? "Zaplanowany przegląd" : "Przegląd"} z {formatDateTime(run.finished_at ?? run.started_at)}
      </p>
    </details>
  );
}

function ScheduleSettings({ brandId }: { brandId: string }) {
  const { data, setData } = useLoad(() => api.topicSettings(brandId), [brandId]);
  const [draft, setDraft] = useState<TopicSettings | null>(null);
  const [error, setError] = useState("");
  if (!data) return null;
  const value = draft ?? data;
  const set = (change: Partial<TopicSettings>) => setDraft({ ...value, ...change });

  async function save(event: FormEvent, close: () => void) {
    event.preventDefault();
    setError("");
    try {
      setData(await api.saveTopicSettings(brandId, value));
      setDraft(null);
      close();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <Popover label={<>
      <Icon name="calendar" size={15} />
      {data.weekly ? `Przegląd: ${WEEKDAYS[data.weekday]}, ${data.time}` : "Przegląd tylko ręcznie"}
      <Icon name="down" size={14} />
    </>}>
      {(close) => (
        <form onSubmit={(event) => save(event, close)} noValidate>
          <div className="row spread">
            <strong>Przegląd co tydzień</strong>
            <Toggle label="Przegląd raz w tygodniu" checked={value.weekly} onChange={(weekly) => set({ weekly })} />
          </div>
          <div className="field-pair">
            <label className="field">
              <span className="field-label">Dzień</span>
              <select value={value.weekday} disabled={!value.weekly} onChange={(e) => set({ weekday: Number(e.target.value) })}>
                {WEEKDAYS.map((day, index) => <option key={day} value={index}>{day}</option>)}
              </select>
            </label>
            <label className="field">
              <span className="field-label">Godzina</span>
              <input type="time" value={value.time} disabled={!value.weekly} onChange={(e) => set({ time: e.target.value })} />
            </label>
          </div>
          <Field label="Na czym się skupić? (opcjonalnie)" value={value.focus} onChange={(focus) => set({ focus })}
            maxLength={300} placeholder="Domyślnie nisza marki, np. prezenty świąteczne" />
          {error && <ErrorNotice message={error} />}
          <Button type="submit" disabled={!draft}>Zapisz</Button>
          <p className="muted small">Ruszy, gdy Studio jest włączone o tej godzinie albo później tego dnia. Każdy przegląd kosztuje: research w sieci i weryfikacja źródeł.</p>
        </form>
      )}
    </Popover>
  );
}

/** Serwis, kategoria i format w jednej linijce: opis formatu bywa całym zdaniem, w całości jest w panelu tematu.
 * Serwis z pomysłu agenta to zwykły tekst („Instagram”), a znaczek potrzebuje klucza serwisu. */
function IdeaLine({ topic }: { topic: Topic }) {
  const { platforms } = useCatalog();
  const platform = platforms.find((item) => topic.idea.platform.toLowerCase().includes(item.name.toLowerCase()));
  return (
    <span className="idea-line">
      {platform && <PlatformMark platform={platform.key} />}
      <span className="clamp-1" title={topic.idea.format}>{topic.category} · {topic.idea.format}</span>
    </span>
  );
}

function TopicTable({ topics, onMove, onOpen }: { topics: Topic[]; onMove: Move; onOpen: (id: number) => void }) {
  return (
    <div className="table-card">
      <table className="data-table">
        <thead><tr><th>Wynik</th><th>Temat</th><th>Tempo</th><th>Dopasowanie</th><th>Źródła</th><th><span className="visually-hidden">Decyzja</span></th></tr></thead>
        <tbody>
          {topics.map((topic) => (
            <tr key={topic.id} onClick={() => onOpen(topic.id)}>
              <td><ScoreRing score={topic.score} /></td>
              <td className="cell-wide">
                <button type="button" className="row-open clamp-2" title={topic.title}>{topic.title}</button>
                <IdeaLine topic={topic} />
              </td>
              <td><Bar value={topic.score_parts.momentum} /></td>
              <td><Bar value={topic.score_parts.fit} /></td>
              <td><Badge tone={VERIFICATION[topic.verification].tone}>{VERIFICATION[topic.verification].label}</Badge></td>
              <td className="row-actions" onClick={(event) => event.stopPropagation()}>
                {topic.status !== "production" && <IconButton icon="studio" label="Do produkcji" onClick={() => onMove(topic, "production")} />}
                {topic.status !== "saved" && <IconButton icon="bookmark" label="Zapisz na później" onClick={() => onMove(topic, "saved")} />}
                {topic.status !== "dismissed" && <IconButton icon="close" label="Odrzuć" onClick={() => onMove(topic, "dismissed")} />}
                {topic.status !== "new" && <IconButton icon="refresh" label="Przywróć do nowych" onClick={() => onMove(topic, "new")} />}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function TopicDrawer({ topic, onMove, onClose, onPrevious, onNext }: {
  topic: Topic; onMove: Move; onClose: () => void; onPrevious?: () => void; onNext?: () => void;
}) {
  const verification = VERIFICATION[topic.verification];
  return (
    <Drawer label={topic.title} title={topic.title} onClose={onClose}
      kicker={<><Badge>{topic.category}</Badge> <Badge tone={verification.tone}>{verification.label}</Badge></>}
      tools={<>
        <IconButton icon="left" label="Poprzedni temat" disabled={!onPrevious} onClick={onPrevious} />
        <IconButton icon="right" label="Następny temat" disabled={!onNext} onClick={onNext} />
      </>}
      footer={<>
        {topic.status !== "production" && <Button onClick={() => onMove(topic, "production")}>Do produkcji</Button>}
        {topic.status !== "saved" && <Button variant="secondary" onClick={() => onMove(topic, "saved")}>Zapisz</Button>}
        {topic.status !== "dismissed" && <Button variant="quiet" onClick={() => onMove(topic, "dismissed")}>Odrzuć</Button>}
        {topic.status !== "new" && <Button variant="quiet" onClick={() => onMove(topic, "new")}>Przywróć do nowych</Button>}
      </>}>
      <div className="topic-numbers">
        <ScoreRing score={topic.score} size={92} />
        <dl>{PARTS.map(([key, label]) => <div key={key}><dt>{label}</dt><dd><Bar value={topic.score_parts[key]} /></dd></div>)}</dl>
      </div>
      <div className="highlight">
        <p className="kicker">Pomysł · {topic.idea.format} · {topic.idea.platform}</p>
        <p className="hook">„{topic.idea.hook}”</p>
      </div>
      {topic.why_now && <><h3>Dlaczego teraz</h3><p>{topic.why_now}</p></>}
      <h3>O co chodzi</h3>
      <p>{topic.summary}</p>
      <h3>Źródła</h3>
      <ul className="sources">
        {topic.sources.map((source) => (
          <li key={source.url}>
            <a href={source.url} target="_blank" rel="noreferrer">{source.title}</a>
            <span className="muted small">{source.publisher}, {source.date}</span>
          </li>
        ))}
      </ul>
      {topic.verification_note && <p className="muted small">Weryfikacja GPT: {topic.verification_note}</p>}
    </Drawer>
  );
}

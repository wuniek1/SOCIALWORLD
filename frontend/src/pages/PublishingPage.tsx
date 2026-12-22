import { useEffect, useState } from "react";
import { useOutletContext, useSearchParams } from "react-router-dom";
import { api } from "../api";
import { OTHER } from "../accounts";
import { nameOf, useCatalog } from "../catalog";
import { Bar } from "../components/charts";
import { DeliveryPanel } from "../components/DeliveryPanel";
import { Icon } from "../components/Icon";
import type { BrandContext } from "../components/Layout";
import { useOnNotification } from "../components/Notifications";
import { PlatformMark } from "../components/PlatformMark";
import { Badge, Button, ConfirmButton, ErrorNotice, Hint, IconButton, Loading, PageHeader, Tabs } from "../components/ui";
import { formatDateTime, formatNumber, formatRatio } from "../format";
import { isSolid } from "../memory";
import { useLoad } from "../useLoad";
import type { Brand, Publication, PublicationMetrics, PublicationResult, PublishingOverview } from "../types";

const TABS = [["kalendarz", "Kalendarz"], ["wyniki", "Wyniki"]] as const;

export function PublishingPage() {
  const { brand, reload } = useOutletContext<BrandContext>();
  const [params, setParams] = useSearchParams();
  const step = brand.progress.find((item) => item.key === "publishing")!;
  const view = params.get("widok") === "wyniki" ? "wyniki" : "kalendarz";

  return (
    <>
      <PageHeader kicker="05 · Publikacja" title={step.name} lead="Zaplanuj gotowe materiały, opublikuj je na połączone konto albo z pakietu i sprawdź wyniki." />
      <Tabs label="Publikacja" tabs={TABS} value={view} onChange={(key) => setParams({ widok: key })} />
      {view === "wyniki" ? <Results brandId={brand.id} /> : <Calendar brand={brand} onPublished={reload} />}
    </>
  );
}

/** Wartość dla pola datetime-local w czasie lokalnym. */
function localInput(date: Date): string {
  const shifted = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
  return shifted.toISOString().slice(0, 16);
}

function tomorrowEvening(): string {
  const date = new Date();
  date.setDate(date.getDate() + 1);
  date.setHours(18, 0, 0, 0);
  return localInput(date);
}

function dayLabel(value: string): string {
  const date = new Date(value);
  const today = new Date();
  const diff = Math.round((new Date(date.toDateString()).getTime() - new Date(today.toDateString()).getTime()) / 86400000);
  if (diff === 0) return "Dziś";
  if (diff === 1) return "Jutro";
  if (diff === -1) return "Wczoraj";
  return date.toLocaleDateString("pl-PL", { weekday: "long", day: "numeric", month: "long" });
}

function Calendar({ brand, onPublished }: { brand: Brand; onPublished: () => Promise<void> }) {
  const { data, setData, error } = useLoad(() => api.publishing(brand.id), [brand.id]);
  const [actionError, setActionError] = useState("");
  useOnNotification("publishing", brand.id, () => { api.publishing(brand.id).then(setData).catch(() => undefined); });
  const sending = data?.items.some((item) => item.delivery === "sending") ?? false;
  useEffect(() => {
    if (!sending) return;
    const timer = setInterval(() => { api.publishing(brand.id).then(setData).catch(() => undefined); }, 3000);
    return () => clearInterval(timer);
  }, [sending, brand.id, setData]);
  if (error) return <ErrorNotice message={error} />;
  if (!data) return <Loading />;

  async function act(action: () => Promise<PublishingOverview>) {
    setActionError("");
    try {
      setData(await action());
    } catch (e) {
      setActionError((e as Error).message);
    }
  }

  const planned = data.items.filter((item) => item.status === "planned");
  const published = data.items.filter((item) => item.status === "published").reverse();
  const days = [...new Set(planned.map((item) => dayLabel(item.scheduled_at)))];

  return (
    <>
      {actionError && <ErrorNotice message={actionError} />}
      <section>
        <h2 className="section-title">Gotowe do publikacji</h2>
        {data.ready.length === 0 ? (
          <p className="empty">Wszystko zaplanowane. Kolejne zatwierdzone materiały pojawią się tutaj.</p>
        ) : (
          <div className="publish-ready">
            {data.ready.map((item) => (
              <ScheduleCard key={item.id} brand={brand} item={item} accounts={data.accounts}
                onSchedule={(payload) => act(() => api.schedulePublication(brand.id, payload))} />
            ))}
          </div>
        )}
      </section>

      <section>
        <h2 className="section-title">Zaplanowane</h2>
        {planned.length === 0 && <p className="empty">Nic nie czeka na publikację.</p>}
        {days.map((day) => (
          <div key={day} className="publish-day">
            <h3>{day}</h3>
            <ul className="row-list">
              {planned.filter((item) => dayLabel(item.scheduled_at) === day).map((item) => (
                <PlannedRow key={item.id} brandId={brand.id} item={item} act={act} onPublished={onPublished} />
              ))}
            </ul>
          </div>
        ))}
      </section>

      {published.length > 0 && (
        <section>
          <h2 className="section-title">Opublikowane</h2>
          <ul className="row-list">
            {published.slice(0, 10).map((item) => (
              <li key={item.id} className="publish-row">
                <PlatformMark platform={item.platform} />
                <div>
                  <strong>{item.title}</strong>
                  <span className="muted"> · {item.place}{item.published_at && ` · ${formatDateTime(item.published_at)}`}</span>
                </div>
                {item.post_url && <a href={item.post_url} target="_blank" rel="noreferrer">Zobacz post</a>}
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}

function ScheduleCard({ brand, item, accounts, onSchedule }: {
  brand: Brand; item: PublishingOverview["ready"][number]; accounts: PublishingOverview["accounts"];
  onSchedule: (payload: { item_id: number; platform: string; scheduled_at: string; channel_id: number | null }) => void;
}) {
  const catalog = useCatalog();
  const [platform, setPlatform] = useState(item.platform);
  const [when, setWhen] = useState(tomorrowEvening());
  const [account, setAccount] = useState("");
  const options = accounts[platform] ?? [];
  const other = accounts[OTHER.key] ?? [];

  function choosePlatform(key: string) {
    setPlatform(key);
    setAccount(key === OTHER.key ? String(other[0].id) : "");
  }

  return (
    <article className="tile publish-card">
      <div className="publish-card-head">
        <PlatformMark platform={platform} />
        <div>
          <strong>{item.title}</strong>
          <span className="muted">{nameOf(catalog.formats, item.format)}</span>
        </div>
      </div>
      <div className="publish-fields">
        <select aria-label="Serwis" value={platform} onChange={(e) => choosePlatform(e.target.value)}>
          {brand.platforms.map((key) => <option key={key} value={key}>{nameOf(catalog.platforms, key)}</option>)}
          {other.length > 0 && <option value={OTHER.key}>{OTHER.name}</option>}
        </select>
        <input aria-label="Termin" type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} />
        {options.length > 0 && (
          <select aria-label="Konto" value={account} onChange={(e) => setAccount(e.target.value)}>
            {platform !== OTHER.key && <option value="">Konto marki</option>}
            {options.map((option) => <option key={option.id} value={option.id}>{option.title}</option>)}
          </select>
        )}
      </div>
      <div className="row">
        <Button onClick={() => onSchedule({ item_id: item.id, platform, scheduled_at: new Date(when).toISOString(),
          channel_id: account ? Number(account) : null })}>Zaplanuj</Button>
        <a className="button button-quiet" href={api.packageUrl(brand.id, item.id)}>Pakiet (ZIP)</a>
      </div>
    </article>
  );
}

const DELIVERY = {
  sending: { tone: "neutral", label: "Wysyłam pliki…" },
  waiting: { tone: "ok", label: "Zlecone" },
  draft: { tone: "warn", label: "Szkic czeka w TikToku" },
  failed: { tone: "error", label: "Nie opublikowano" },
} as const;

function deliveryLabel(item: Publication): string {
  if (item.delivery === "waiting" && item.delivery_when === "now") return "Publikuję…";
  return item.delivery ? DELIVERY[item.delivery].label : "";
}

function PlannedRow({ brandId, item, act, onPublished }: {
  brandId: string; item: Publication; act: (action: () => Promise<PublishingOverview>) => Promise<void>;
  onPublished: () => Promise<void>;
}) {
  const [mode, setMode] = useState<"" | "publish" | "move">("");
  const [url, setUrl] = useState("");
  const [when, setWhen] = useState(localInput(new Date(item.scheduled_at)));
  const [copied, setCopied] = useState(false);
  const [delivering, setDelivering] = useState(false);
  const inDelivery = item.delivery === "sending" || item.delivery === "waiting";

  return (
    <li className={`publish-row${item.overdue ? " publish-overdue" : ""}`}>
      <PlatformMark platform={item.platform} />
      <div className="publish-main">
        <strong>{new Date(item.scheduled_at).toLocaleTimeString("pl-PL", { hour: "2-digit", minute: "2-digit" })} · {item.title}</strong>
        <span className="muted small"> {item.place}</span>
        {item.overdue && !item.delivery && <Badge tone="warn">Czas minął</Badge>}
        {item.delivery && <Badge tone={DELIVERY[item.delivery].tone}>{deliveryLabel(item)}</Badge>}
        {item.delivery_error && <p className="status-error">{item.delivery_error}</p>}
        {item.delivery === "draft" && <p className="muted small">Otwórz skrzynkę w aplikacji TikTok, opublikuj szkic i wklej adres posta przyciskiem „Opublikowane”.</p>}
        {mode === "publish" && (
          <form className="row" onSubmit={(e) => { e.preventDefault(); act(async () => {
            const result = await api.markPublished(brandId, item.id, url.trim());
            await onPublished();
            return result;
          }); }}>
            <input type="url" required placeholder="Adres posta, np. https://www.instagram.com/p/…" value={url}
              onChange={(e) => setUrl(e.target.value)} />
            <Button type="submit">Zapisz</Button>
          </form>
        )}
        {mode === "move" && (
          <div className="row">
            <input type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} />
            <Button onClick={() => act(() => api.reschedulePublication(brandId, item.id, new Date(when).toISOString()))}>Przesuń</Button>
          </div>
        )}
      </div>
      <div className="publish-actions">
        <a className="icon-button" href={api.packageUrl(brandId, item.item_id)} aria-label="Pobierz pakiet do publikacji (ZIP)"
          title="Pobierz pakiet do publikacji (ZIP)"><Icon name="download" size={17} /></a>
        {!inDelivery && <IconButton icon="calendar" label="Zmień termin" aria-expanded={mode === "move"} onClick={() => setMode(mode === "move" ? "" : "move")} />}
        <Button variant="quiet" onClick={async () => {
          try { await navigator.clipboard.writeText(item.caption); setCopied(true); } catch { setCopied(false); }
        }}>{copied ? "Skopiowano ✓" : "Kopiuj opis"}</Button>
        {item.delivery === "waiting" && item.delivery_when === "scheduled" && (
          <ConfirmButton label="Wycofaj" question="Wycofać zlecenie?" confirm="Tak, wycofaj"
            onConfirm={() => act(() => api.withdrawDelivery(brandId, item.id))} />
        )}
        {!inDelivery && (
          <>
            <Button variant={item.connected && item.delivery !== "draft" ? "quiet" : "secondary"}
              onClick={() => setMode(mode === "publish" ? "" : "publish")}>Opublikowane</Button>
            {item.connected && item.delivery !== "draft" && (
              <Button onClick={() => setDelivering(true)}>{item.delivery === "failed" ? "Spróbuj ponownie" : "Opublikuj"}</Button>
            )}
            <ConfirmButton label="Usuń" question="Usunąć z planu?" onConfirm={() => act(() => api.deletePublication(brandId, item.id))} />
          </>
        )}
      </div>
      {delivering && (
        <DeliveryPanel brandId={brandId} publication={item} onClose={() => setDelivering(false)}
          onSent={(overview) => { setDelivering(false); act(async () => overview); }} />
      )}
    </li>
  );
}

function Results({ brandId }: { brandId: string }) {
  const { data, setData, error } = useLoad(() => api.publicationResults(brandId), [brandId]);
  if (error) return <ErrorNotice message={error} />;
  if (!data) return <Loading />;

  const best = [...data.results].sort((a, b) => (b.vs_median ?? 0) - (a.vs_median ?? 0))[0];
  const views = data.results.reduce((sum, row) => sum + (row.metrics.views ?? 0), 0);

  return (
    <>
      <div className="stat-tiles">
        <div className="tile stat-tile"><span className="muted">Opublikowane</span><strong>{data.results.length}</strong></div>
        <div className="tile stat-tile"><span className="muted">Wyświetlenia razem</span><strong>{formatNumber(views)}</strong></div>
        <div className="tile stat-tile"><span className="muted">Najlepszy względem mediany</span>
          <strong>{best?.vs_median ? formatRatio(best.vs_median) : "—"}</strong>
          {best?.vs_median && <span className="muted">{best.title}</span>}</div>
      </div>
      {data.results.length === 0 ? (
        <p className="empty">Po oznaczeniu publikacji w Kalendarzu zobaczysz tu wyniki: z danych Twoich kont w Virtual Hunter
          (odświeżanie kont) albo wpisane ręcznie.</p>
      ) : (
        <ul className="row-list">
          {data.results.map((row) => <ResultRow key={row.id} brandId={brandId} row={row} best={best.vs_median ?? 0}
            onSaved={(results) => setData({ results })} />)}
        </ul>
      )}
      <Lessons brandId={brandId} ready={data.results.length >= 2} />
    </>
  );
}

/** Propozycje Analityka wyników. Czekają na decyzję, a do pamięci marki trafiają dopiero zatwierdzone. */
function Lessons({ brandId, ready }: { brandId: string; ready: boolean }) {
  const { data, setData, error } = useLoad(() => api.proposedInsights(brandId), [brandId]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  useOnNotification("lessons", brandId, () => { api.proposedInsights(brandId).then(setData).catch(() => undefined); });

  async function act(action: () => Promise<string>) {
    setBusy(true);
    setMessage("");
    try {
      setMessage(await action());
    } catch (e) {
      setMessage((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const analyse = () => act(async () => {
    const { insights } = await api.publicationInsights(brandId);
    setData({ insights });
    return insights.length ? "" : "Wyniki niczego jeszcze nie rozstrzygają. Wróć po kolejnych publikacjach.";
  });

  const decide = (id: number, status: "active" | "rejected") => act(async () => {
    await api.setMemory(brandId, id, status);
    setData(await api.proposedInsights(brandId));
    return status === "active" ? "Wniosek jest w pamięci marki. Załoga użyje go w następnych materiałach." : "";
  });

  return (
    <section className="card insights">
      <div className="section-head">
        <div className="title-row">
          <h2>Wnioski Analityka wyników</h2>
          <Hint><p>Co powtórzyć, a czego unikać. Raz w tygodniu Studio przygotowuje je samo, gdy włączony jest cotygodniowy przegląd
            tematów. Zatwierdzone dostaje cała Załoga. Wniosek z mniej niż 3 publikacji agenci traktują jako przypuszczenie.</p></Hint>
        </div>
        <Button variant="secondary" disabled={busy || !ready} onClick={analyse}>{busy ? "Pracuję…" : "Wyciągnij wnioski"}</Button>
      </div>
      {error && <ErrorNotice message={error} />}
      {message && <p className="muted" role="status">{message}</p>}
      {data && data.insights.length > 0 && (
        <ul className="insight-list">
          {data.insights.map((lesson) => (
            <li key={lesson.id}>
              <span>{lesson.text}</span>
              <div className="row">
                <Badge tone={isSolid(lesson) ? "ok" : "neutral"}>{isSolid(lesson) ? `Potwierdza: ${lesson.evidence} publ.` : "Do sprawdzenia"}</Badge>
                <Button variant="quiet" disabled={busy} onClick={() => decide(lesson.id, "active")}>Dodaj do pamięci</Button>
                <Button variant="quiet" disabled={busy} onClick={() => decide(lesson.id, "rejected")}>Odrzuć</Button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

const METRICS: [keyof PublicationMetrics, string][] = [
  ["views", "Wyświetlenia"], ["likes", "Polubienia"], ["comments", "Komentarze"], ["shares", "Udostępnienia"], ["saves", "Zapisy"],
];

const SOURCES = { account: "z danych konta (Virtual Hunter)", zernio: "z Zernio", manual: "wpisane ręcznie" };

function ResultRow({ brandId, row, best, onSaved }: {
  brandId: string; row: PublicationResult; best: number; onSaved: (results: PublicationResult[]) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<PublicationMetrics>(row.metrics);
  const [error, setError] = useState("");

  async function save() {
    setError("");
    try {
      onSaved((await api.saveMetrics(brandId, row.id, draft)).results);
      setEditing(false);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <li className="result-row">
      <div className="result-head">
        <PlatformMark platform={row.platform} />
        <div>
          <strong>{row.title}</strong>
          <span className="muted"> · {row.place} · {row.published_at && formatDateTime(row.published_at)}{row.post_url && <> · <a href={row.post_url} target="_blank" rel="noreferrer">post</a></>}</span>
        </div>
        {row.vs_median !== null && (
          <span className="result-ratio" title="Wynik względem mediany konta">
            <Bar value={row.vs_median} max={best} text={formatRatio(row.vs_median)} />
            <span className="muted small">mediany konta</span>
          </span>
        )}
      </div>
      <div className="result-metrics">
        {METRICS.filter(([key]) => row.metrics[key] !== undefined && row.metrics[key] !== null).map(([key, label]) => (
          <span key={key}><strong>{formatNumber(row.metrics[key] ?? null)}</strong> {label.toLowerCase()}</span>
        ))}
        {Object.keys(row.metrics).length === 0 && <span className="muted">Brak danych.</span>}
        <span className="muted">{SOURCES[row.source]}</span>
        {row.source === "manual" && <Button variant="quiet" onClick={() => setEditing(!editing)}>{editing ? "Zamknij" : "Wpisz wyniki"}</Button>}
      </div>
      {editing && (
        <div className="row metrics-form">
          {METRICS.map(([key, label]) => (
            <label key={key} className="field">
              <span className="field-label">{label}</span>
              <input type="number" min={0} value={draft[key] ?? ""}
                onChange={(e) => setDraft({ ...draft, [key]: e.target.value === "" ? null : Number(e.target.value) })} />
            </label>
          ))}
          <Button onClick={save}>Zapisz wyniki</Button>
        </div>
      )}
      {error && <ErrorNotice message={error} />}
    </li>
  );
}

import { useState, type FormEvent } from "react";
import { api } from "../api";
import { nameOf, useCatalog } from "../catalog";
import { formatCompact, formatDateTime, formatNumber } from "../format";
import { useLoad } from "../useLoad";
import type { Candidate, Channel, DiscoveryProfile } from "../types";
import { countBy, PlatformFilter } from "./PlatformFilter";
import { Badge, Button, ErrorNotice, Field, Loading } from "./ui";

const REGIONS: [string, string][] = [
  ["PL", "Polska"], ["", "Cały świat"], ["US", "USA"], ["GB", "Wielka Brytania"], ["DE", "Niemcy"],
  ["CZ", "Czechy"], ["UA", "Ukraina"], ["ES", "Hiszpania"], ["FR", "Francja"], ["IT", "Włochy"],
];
const LANGUAGES: [string, string][] = [["pl", "Polski"], ["en", "Angielski"], ["", "Dowolny"]];
const PERIODS: [string, string][] = [["7", "Ostatnie 7 dni"], ["30", "Ostatnie 30 dni"], ["90", "Ostatnie 90 dni"]];
const FORMATS: [string, string][] = [["any", "Wszystkie"], ["short", "Krótkie: shorts, rolki"], ["long", "Dłuższe filmy"]];
const SIZES: [string, string, number, number][] = [
  ["all", "Dowolna wielkość", 0, 0],
  ["rising", "Wschodzące: do 10 tys. obserwujących", 0, 10_000],
  ["small_mid", "Małe i średnie: do 100 tys.", 0, 100_000],
  ["mid", "Średnie: 10–100 tys.", 10_000, 100_000],
  ["big", "Duże: od 100 tys.", 100_000, 0],
];
const sizeKey = (profile: DiscoveryProfile) =>
  SIZES.find(([, , min, max]) => min === profile.min_subscribers && max === profile.max_subscribers)?.[0] ?? "all";

type Props = { brandId: string; onObserved: (channel: Channel) => void };

export function CompetitorSearch({ brandId, onObserved }: Props) {
  const { data, setData, error } = useLoad(
    () => Promise.all([api.discovery(brandId), api.discoveryResults(brandId)]),
    [brandId],
  );
  const [notes, setNotes] = useState<string[]>([]);

  if (error) return <ErrorNotice message={error} />;
  if (!data) return <Loading />;
  const [profile, candidates] = data;

  return (
    <section className="card search">
      <h2>Szukaj konkurencji</h2>
      <p className="field-hint">
        Łowca trendów przeszuka internet i znajdzie najaktywniejsze konta z największym ruchem
        na YouTube, Instagramie, TikToku, Facebooku i LinkedInie.
      </p>
      <SearchForm brandId={brandId} profile={profile}
        onDone={(saved, result) => { setData([saved, result.candidates]); setNotes(result.notes); }} />
      {notes.map((note) => <p key={note} className="notice notice-info">{note}</p>)}
      <Results brandId={brandId} candidates={candidates} lastRun={profile.last_run_at} onObserved={onObserved}
        onChange={(next) => setData([profile, next])} />
    </section>
  );
}

type FormProps = {
  brandId: string;
  profile: DiscoveryProfile;
  onDone: (profile: DiscoveryProfile, result: { candidates: Candidate[]; notes: string[] }) => void;
};

function SearchForm({ brandId, profile, onDone }: FormProps) {
  const [query, setQuery] = useState(profile.phrases.join(", "));
  const [region, setRegion] = useState(profile.region);
  const [language, setLanguage] = useState(profile.language);
  const [period, setPeriod] = useState(String(profile.period_days));
  const [format, setFormat] = useState<string>(profile.video_format);
  const [size, setSize] = useState(sizeKey(profile));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function search(event: FormEvent) {
    event.preventDefault();
    const phrases = query.split(",").map((p) => p.trim()).filter(Boolean);
    if (phrases.length === 0) return setError("Wpisz, czego szukasz.");
    if (phrases.length > 5) return setError("Najwyżej 5 fraz, oddzielonych przecinkami.");
    const [, , min_subscribers, max_subscribers] = SIZES.find(([key]) => key === size)!;
    setBusy(true);
    setError("");
    try {
      const saved = await api.saveDiscovery(brandId, {
        phrases, region, language, period_days: Number(period),
        video_format: format as DiscoveryProfile["video_format"], min_subscribers, max_subscribers,
      });
      const result = await api.runDiscovery(brandId);
      onDone({ ...saved, last_run_at: new Date().toISOString() }, result);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={search} noValidate>
      <div className="search-row">
        <Field label="Czego szukasz?" value={query} onChange={setQuery} maxLength={300}
          hint="Temat albo kilka fraz po przecinku, np. parzenie kawy, latte art"
          placeholder="np. parzenie kawy, espresso w domu" />
        <Button type="submit" disabled={busy} className="button-large">{busy ? "Szukam…" : "Szukaj"}</Button>
      </div>
      {busy && <p className="notice notice-info">Łowca trendów przeszukuje internet. To potrwa do minuty.</p>}
      <details className="more-options">
        <summary>Więcej opcji</summary>
        <div className="direction-grid">
          <Select label="Kraj" value={region} onChange={setRegion} options={REGIONS} />
          <Select label="Język treści" value={language} onChange={setLanguage} options={LANGUAGES} />
          <Select label="Aktywność w okresie" value={period} onChange={setPeriod} options={PERIODS} />
          <Select label="Rodzaj treści" value={format} onChange={setFormat} options={FORMATS} />
          <Select label="Wielkość konta" value={size} onChange={setSize}
            options={SIZES.map(([key, label]) => [key, label])} />
        </div>
      </details>
      {error && <ErrorNotice message={error} />}
    </form>
  );
}

function Select({ label, value, onChange, options }: {
  label: string; value: string; onChange: (value: string) => void; options: [string, string][];
}) {
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        {options.map(([key, name]) => <option key={key} value={key}>{name}</option>)}
      </select>
    </label>
  );
}

type ResultsProps = {
  brandId: string;
  candidates: Candidate[];
  lastRun: string | null;
  onObserved: (channel: Channel) => void;
  onChange: (candidates: Candidate[]) => void;
};

function Results({ brandId, candidates, lastRun, onObserved, onChange }: ResultsProps) {
  const { platforms } = useCatalog();
  const [platform, setPlatform] = useState("all");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [confirming, setConfirming] = useState(false);

  if (!lastRun) return null;
  if (candidates.length === 0) {
    return <p className="muted results-empty">Brak nowych kont. Zmień frazy albo opcje wyszukiwania.</p>;
  }

  const key = (c: Candidate) => `${c.platform}:${c.external_id}`;
  const shown = candidates.filter((c) => platform === "all" || c.platform === platform);

  async function act(candidate: Candidate, action: () => Promise<void>) {
    setBusy(key(candidate));
    setError("");
    try {
      await action();
      onChange(candidates.filter((c) => key(c) !== key(candidate)));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy("");
    }
  }

  return (
    <div className="results">
      <div className="section-head">
        <div>
          <h3>Znalezione konta</h3>
          <p className="field-hint">Wyszukiwanie z {formatDateTime(lastRun)}. Najaktywniejsze konta są na górze.</p>
        </div>
        <div className="results-tools">
          <PlatformFilter value={platform} onChange={setPlatform} counts={countBy(candidates)} />
          {confirming ? (
            <span className="row">
              Wyczyścić listę?
              <Button variant="quiet" onClick={async () => {
                try { await api.clearDiscovery(brandId); onChange([]); } catch (e) { setError((e as Error).message); }
                setConfirming(false);
              }}>Tak</Button>
              <Button variant="quiet" onClick={() => setConfirming(false)}>Nie</Button>
            </span>
          ) : (
            <Button variant="quiet" onClick={() => setConfirming(true)}>Wyczyść wyniki</Button>
          )}
        </div>
      </div>
      {error && <ErrorNotice message={error} />}
      <ul className="candidate-list">
        {shown.map((candidate) => (
          <li key={key(candidate)} className="candidate">
            <div className="candidate-main">
              <strong>
                <Badge>{nameOf(platforms, candidate.platform)}</Badge>{" "}
                <a href={candidate.url} target="_blank" rel="noreferrer">{candidate.title}</a>
                {candidate.handle && candidate.handle !== candidate.title && <span className="muted"> {candidate.handle}</span>}
              </strong>
              {candidate.reason && <span>{candidate.reason}</span>}
              <span className="candidate-facts">
                {candidate.followers != null && <span>{formatCompact(candidate.followers)} obserwujących</span>}
                {candidate.content_types.length > 0 && <span>{candidate.content_types.join(", ")}</span>}
                {candidate.reach_ratio != null && candidate.reach_ratio >= 3 && (
                  <Badge tone="ok">Viralowy film: {candidate.reach_ratio.toLocaleString("pl-PL")}× obserwujących</Badge>
                )}
                {candidate.best_content_url && (
                  <a href={candidate.best_content_url} target="_blank" rel="noreferrer">
                    {candidate.best_content_title || "Najpopularniejszy materiał"}
                    {candidate.best_content_views != null && ` (${formatNumber(candidate.best_content_views)} wyświetleń)`}
                  </a>
                )}
              </span>
            </div>
            <div className="candidate-actions">
              <Button variant="secondary" disabled={busy === key(candidate)}
                onClick={() => act(candidate, async () =>
                  onObserved(await api.addChannel(brandId, candidate.url, "competitor", candidate.platform)))}>
                {busy === key(candidate) ? "Dodaję…" : "Obserwuj"}
              </Button>
              <Button variant="quiet" disabled={busy === key(candidate)}
                onClick={() => act(candidate, () => api.dismissCandidate(brandId, candidate.platform, candidate.external_id))}>
                Pomiń
              </Button>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}

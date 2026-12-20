import { useState, type FormEvent } from "react";
import { api } from "../api";
import { formatCompact, formatDateTime, formatNumber } from "../format";
import { useLoad } from "../useLoad";
import type { Candidate, Channel, DiscoveryProfile } from "../types";
import { Badge, Button, ErrorNotice, Field, Loading } from "./ui";

const REGIONS: [string, string][] = [
  ["PL", "Polska"], ["", "Cały świat"], ["US", "USA"], ["GB", "Wielka Brytania"], ["DE", "Niemcy"],
  ["CZ", "Czechy"], ["UA", "Ukraina"], ["ES", "Hiszpania"], ["FR", "Francja"], ["IT", "Włochy"],
];
const LANGUAGES: [string, string][] = [["pl", "Polski"], ["en", "Angielski"], ["", "Dowolny"]];
const PERIODS: [number, string][] = [[7, "Ostatnie 7 dni"], [30, "Ostatnie 30 dni"], [90, "Ostatnie 90 dni"]];
const FORMATS: [string, string][] = [["any", "Wszystkie filmy"], ["short", "Tylko Shorts"], ["long", "Tylko dłuższe filmy"]];
const SIZES: [string, string, number, number][] = [
  ["all", "Dowolna wielkość", 0, 0],
  ["rising", "Wschodzące: do 10 tys. subskrypcji", 0, 10_000],
  ["mid", "Średnie: 10–100 tys.", 10_000, 100_000],
  ["small_mid", "Małe i średnie: do 100 tys.", 0, 100_000],
  ["big", "Duże: od 100 tys.", 100_000, 0],
];
const sizeKey = (profile: DiscoveryProfile) =>
  SIZES.find(([, , min, max]) => min === profile.min_subscribers && max === profile.max_subscribers)?.[0] ?? "all";

type Props = { brandId: string; onAdded: (channel: Channel) => void };

export function Discovery({ brandId, onAdded }: Props) {
  const { data, setData, error } = useLoad(
    () => Promise.all([api.discovery(brandId), api.discoveryResults(brandId)]),
    [brandId],
  );
  if (error) return <ErrorNotice message={error} />;
  if (!data) return <Loading />;
  const [profile, candidates] = data;

  return (
    <section className="card discovery">
      <h2>Znajdź konkurencję na YouTube</h2>
      <p className="field-hint">
        Studio przeszuka YouTube według Twojego kierunku i pokaże kanały, których filmy rosną najszybciej
        względem wielkości kanału.
      </p>
      <DirectionForm brandId={brandId} profile={profile}
        onResults={(next, results) => setData([next, results])} />
      <Results brandId={brandId} candidates={candidates} lastRun={profile.last_run_at} onAdded={onAdded}
        onChange={(next) => setData([profile, next])} />
    </section>
  );
}

type FormProps = {
  brandId: string;
  profile: DiscoveryProfile;
  onResults: (profile: DiscoveryProfile, results: Candidate[]) => void;
};

function DirectionForm({ brandId, profile, onResults }: FormProps) {
  const [phrases, setPhrases] = useState(profile.phrases.join("\n"));
  const [region, setRegion] = useState(profile.region);
  const [language, setLanguage] = useState(profile.language);
  const [period, setPeriod] = useState(profile.period_days);
  const [format, setFormat] = useState(profile.video_format);
  const [size, setSize] = useState(sizeKey(profile));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const phraseList = phrases.split("\n").map((p) => p.trim()).filter(Boolean);
  const cost = phraseList.length * 102;

  async function search(event: FormEvent) {
    event.preventDefault();
    if (phraseList.length === 0) return setError("Wpisz co najmniej jedną frazę.");
    if (phraseList.length > 5) return setError("Najwyżej 5 fraz naraz.");
    const [, , min_subscribers, max_subscribers] = SIZES.find(([key]) => key === size)!;
    setBusy(true);
    setError("");
    try {
      const saved = await api.saveDiscovery(brandId, {
        phrases: phraseList, region, language, period_days: period, video_format: format,
        min_subscribers, max_subscribers,
      });
      const results = await api.runDiscovery(brandId);
      onResults({ ...saved, last_run_at: new Date().toISOString() }, results);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={search} noValidate className="direction">
      <Field label="O czym są filmy, których szukasz?" multiline value={phrases} onChange={setPhrases}
        hint="Jedna fraza w linii, najwyżej 5. Wpisz to, czego szukałby Twój widz."
        placeholder={"np. parzenie kawy\nespresso w domu\nlatte art"} />
      <div className="direction-grid">
        <Select label="Kraj" value={region} onChange={setRegion} options={REGIONS} />
        <Select label="Język filmów" value={language} onChange={setLanguage} options={LANGUAGES} />
        <Select label="Okres" value={String(period)} onChange={(v) => setPeriod(Number(v))}
          options={PERIODS.map(([value, label]) => [String(value), label])} />
        <Select label="Format" value={format} onChange={(v) => setFormat(v as DiscoveryProfile["video_format"])} options={FORMATS} />
        <Select label="Wielkość kanału" value={size} onChange={setSize}
          options={SIZES.map(([key, label]) => [key, label])} />
      </div>
      {error && <ErrorNotice message={error} />}
      <div className="row">
        <Button type="submit" disabled={busy}>{busy ? "Szukam kanałów…" : "Szukaj kanałów"}</Button>
        <span className="muted">
          {phraseList.length > 0 && `Zużyje do ${formatNumber(cost)} z 10 000 dziennych jednostek YouTube.`}
        </span>
      </div>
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
  onAdded: (channel: Channel) => void;
  onChange: (candidates: Candidate[]) => void;
};

function Results({ brandId, candidates, lastRun, onAdded, onChange }: ResultsProps) {
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  if (!lastRun) return null;
  if (candidates.length === 0) {
    return <p className="muted results-empty">Brak nowych kanałów. Zmień frazy, okres albo wielkość kanału.</p>;
  }

  async function act(candidate: Candidate, action: () => Promise<void>) {
    setBusy(candidate.external_id);
    setError("");
    try {
      await action();
      onChange(candidates.filter((c) => c.external_id !== candidate.external_id));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy("");
    }
  }

  return (
    <div className="results">
      <h3>Znalezione kanały · {candidates.length}</h3>
      <p className="field-hint">
        Wyszukiwanie z {formatDateTime(lastRun)}. Najwyżej są kanały, których najlepszy film ma najwięcej
        wyświetleń w stosunku do liczby subskrypcji.
      </p>
      {error && <ErrorNotice message={error} />}
      <ul className="candidate-list">
        {candidates.map((candidate) => (
          <li key={candidate.external_id} className="candidate">
            {candidate.thumbnail_url && (
              <img src={candidate.thumbnail_url} alt="" className="channel-avatar"
                onError={(event) => { event.currentTarget.hidden = true; }} />
            )}
            <div className="candidate-main">
              <strong>
                <a href={`https://www.youtube.com/channel/${candidate.external_id}`} target="_blank" rel="noreferrer">
                  {candidate.title}
                </a>
                {candidate.reach_ratio != null && candidate.reach_ratio >= 3 && (
                  <> <Badge tone="ok">{candidate.reach_ratio.toLocaleString("pl-PL")}× subskrypcji</Badge></>
                )}
              </strong>
              <span>
                {formatCompact(candidate.subscribers)} subskrypcji · najlepszy film:{" "}
                <a href={`https://www.youtube.com/watch?v=${candidate.best_video_id}`} target="_blank" rel="noreferrer">
                  {candidate.best_video_title}
                </a>{" "}
                ({formatNumber(candidate.best_video_views)} wyświetleń)
              </span>
              <span className="muted">
                Trafienia: {candidate.matched_videos} · frazy: {candidate.phrases.join(", ")}
              </span>
            </div>
            <div className="candidate-actions">
              <Button variant="secondary" disabled={busy === candidate.external_id}
                onClick={() => act(candidate, async () => onAdded(await api.addChannel(brandId, candidate.external_id, "competitor", "youtube")))}>
                {busy === candidate.external_id ? "Dodaję…" : "Dodaj do konkurencji"}
              </Button>
              <Button variant="quiet" disabled={busy === candidate.external_id}
                onClick={() => act(candidate, () => api.dismissCandidate(brandId, candidate.external_id))}>
                Pomiń
              </Button>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}

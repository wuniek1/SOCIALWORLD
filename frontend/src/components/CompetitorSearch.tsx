import { useState, type FormEvent } from "react";
import { api } from "../api";
import { formatCompact, formatDateTime } from "../format";
import { useLoad } from "../useLoad";
import type { Candidate, Channel, DiscoveryProfile } from "../types";
import { countBy, PlatformFilter } from "./PlatformFilter";
import { AccountAvatar } from "./AccountAvatar";
import { Badge, Button, ConfirmButton, ErrorNotice, IconButton, Loading } from "./ui";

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
const VIRAL = 3; // film obejrzało co najmniej 3 razy więcej osób, niż konto ma obserwujących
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
    <section>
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
    <form className="card search" onSubmit={search} noValidate>
      <div className="search-row">
        <input type="search" aria-label="Czego szukasz? Temat albo kilka fraz po przecinku" value={query} maxLength={300}
          onChange={(e) => setQuery(e.target.value)} placeholder="Czego szukasz? Np. parzenie kawy, espresso w domu" />
        <Button type="submit" disabled={busy}>{busy ? "Szukam…" : "Szukaj"}</Button>
      </div>
      <div className="search-options">
        <Select label="Kraj" value={region} onChange={setRegion} options={REGIONS} />
        <Select label="Język" value={language} onChange={setLanguage} options={LANGUAGES} />
        <Select label="Aktywność" value={period} onChange={setPeriod} options={PERIODS} />
        <Select label="Treści" value={format} onChange={setFormat} options={FORMATS} />
        <Select label="Wielkość konta" value={size} onChange={setSize}
          options={SIZES.map(([key, label]) => [key, label])} />
      </div>
      {busy && <p className="notice notice-info">Łowca trendów przeszukuje YouTube, Instagram, TikTok, Facebook i LinkedIn. To potrwa do minuty.</p>}
      {error && <ErrorNotice message={error} />}
    </form>
  );
}

function Select({ label, value, onChange, options }: {
  label: string; value: string; onChange: (value: string) => void; options: [string, string][];
}) {
  return (
    <label>
      <span>{label}</span>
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
  const [platform, setPlatform] = useState("all");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [opened, setOpened] = useState("");

  if (!lastRun) return null;
  if (candidates.length === 0) {
    return <p className="empty">Brak nowych kont. Zmień frazy albo opcje wyszukiwania.</p>;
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
    <>
      <div className="toolbar">
        <PlatformFilter value={platform} onChange={setPlatform} counts={countBy(candidates)} />
        <span className="toolbar-end muted small">
          Wyszukiwanie z {formatDateTime(lastRun)}
          <ConfirmButton label="Wyczyść wyniki" question="Wyczyścić listę?" confirm="Tak" onConfirm={async () => {
            try { await api.clearDiscovery(brandId); onChange([]); } catch (e) { setError((e as Error).message); }
          }} />
        </span>
      </div>
      {error && <ErrorNotice message={error} />}
      <ul className="row-list">
        {shown.map((candidate) => {
          const id = key(candidate);
          const open = opened === id;
          return (
            <li key={id} className="candidate">
              <AccountAvatar brandId={brandId} kind="candidate" account={candidate} name={candidate.title} />
              <div className="row-main">
                <span>
                  <a href={candidate.url} target="_blank" rel="noreferrer">{candidate.title}</a>
                  {candidate.handle && candidate.handle !== candidate.title && <span className="muted small"> {candidate.handle}</span>}
                </span>
                {candidate.reason && <span className={`muted small${open ? "" : " clamp-1"}`}>{candidate.reason}</span>}
                {open && (
                  <span className="muted small">
                    {candidate.content_types.length > 0 && <>Treści: {candidate.content_types.join(", ")}. </>}
                    {candidate.best_content_url && (
                      <>Najlepszy materiał: <a href={candidate.best_content_url} target="_blank" rel="noreferrer">
                        {candidate.best_content_title || "otwórz"}</a>
                        {candidate.best_content_views !== null && `, ${formatCompact(candidate.best_content_views)} wyświetleń`}</>
                    )}
                  </span>
                )}
              </div>
              <span className="candidate-number">
                {candidate.followers !== null && <><strong>{formatCompact(candidate.followers)}</strong><span className="muted small">obserwujących</span></>}
              </span>
              <span className="candidate-viral">
                {candidate.reach_ratio !== null && candidate.reach_ratio >= VIRAL && (
                  <Badge tone="ok">Viral {candidate.reach_ratio.toLocaleString("pl-PL")}×</Badge>
                )}
              </span>
              <span className="row-actions">
                <Button variant="secondary" disabled={busy === id}
                  onClick={() => act(candidate, async () =>
                    onObserved(await api.addChannel(brandId, candidate.url, "competitor", candidate.platform)))}>
                  {busy === id ? "Dodaję…" : "Obserwuj"}
                </Button>
                <IconButton icon="close" label={`Pomiń ${candidate.title}`} disabled={busy === id}
                  onClick={() => act(candidate, () => api.dismissCandidate(brandId, candidate.platform, candidate.external_id))} />
                <IconButton icon="down" label={open ? "Zwiń" : "Pokaż więcej"} aria-expanded={open} className={open ? "turned" : ""}
                  onClick={() => setOpened(open ? "" : id)} />
              </span>
            </li>
          );
        })}
      </ul>
    </>
  );
}

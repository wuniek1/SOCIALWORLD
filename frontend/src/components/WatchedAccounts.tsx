import { useState, type FormEvent } from "react";
import { api } from "../api";
import { nameOf, useCatalog } from "../catalog";
import { formatCompact, formatDate, formatDateTime, formatNumber, formatRatio } from "../format";
import { useLoad } from "../useLoad";
import type { Channel, DataSources, VideoRow } from "../types";
import { countBy, PlatformFilter } from "./PlatformFilter";
import { Badge, Button, ErrorNotice, Field, Loading } from "./ui";

const STANDOUT = 3;
const PROFILE_URL: Record<string, (id: string) => string> = {
  youtube: (id) => `https://www.youtube.com/channel/${id}`,
  instagram: (id) => `https://www.instagram.com/${id}/`,
  tiktok: (id) => `https://www.tiktok.com/@${id}`,
  facebook: (id) => `https://www.facebook.com/${id}`,
  linkedin: (id) => `https://www.linkedin.com/company/${id}/`,
};

const APIFY_PLATFORMS = new Set(["instagram", "tiktok", "facebook"]);
const KIND_LABELS: Record<string, string> = {
  short: "Short", reel: "Rolka", carousel: "Karuzela", image: "Zdjęcie", post: "Post", video: "Wideo",
};
export const APIFY_COST_HINT =
  "Odświeżenie Instagrama, TikToka i Facebooka jest płatne w Apify: ok. 0,003 USD za profil Instagrama " +
  "i ok. 0,10 USD za profil TikToka lub stronę Facebooka.";

export const canRefresh = (channel: Channel, sources: DataSources) =>
  (channel.platform === "youtube" && sources.youtube) || (APIFY_PLATFORMS.has(channel.platform) && sources.apify);

const profileUrl = (channel: Channel) =>
  channel.platform === "youtube" && !channel.external_id.startsWith("UC")
    ? `https://www.youtube.com/@${channel.external_id}`
    : PROFILE_URL[channel.platform](channel.external_id);

type WatchedProps = {
  brandId: string;
  channels: Channel[];
  sources: DataSources;
  onAdded: (channel: Channel) => void;
  onChange: (channel: Channel) => void;
  onReplace: (channels: Channel[]) => void;
  onRemoved: (id: number) => void;
};

export function WatchedAccounts({ brandId, channels, sources, onAdded, onChange, onReplace, onRemoved }: WatchedProps) {
  const { platform_data } = useCatalog();
  const [platform, setPlatform] = useState("all");
  const [syncing, setSyncing] = useState(false);
  const [error, setError] = useState("");
  const shown = channels.filter((c) => platform === "all" || c.platform === platform);
  const note = platform_data.find((item) => item.key === platform)?.note;
  const refreshable = channels.some((c) => canRefresh(c, sources));
  const [notes, setNotes] = useState<string[]>([]);

  async function syncAll() {
    setSyncing(true);
    setError("");
    try {
      const result = await api.syncChannels(brandId, "competitor");
      onReplace(result.channels);
      setNotes(result.notes);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSyncing(false);
    }
  }

  return (
    <section className="watched">
      <div className="section-head">
        <p className="field-hint">Konta, które masz na oku. Swoje konta znajdziesz w zakładce „Moje konta”.</p>
        {refreshable && (
          <Button variant="secondary" onClick={syncAll} disabled={syncing}>
            {syncing ? "Pobieram dane… to potrwa do kilku minut" : "Odśwież dane wszystkich kont"}
          </Button>
        )}
      </div>
      {error && <ErrorNotice message={error} />}
      {notes.map((note) => <p key={note} className="notice notice-info">{note}</p>)}
      {sources.apify && channels.some((c) => APIFY_PLATFORMS.has(c.platform)) && (
        <p className="field-hint">{APIFY_COST_HINT}</p>
      )}
      <div className="watched-toolbar">
        <PlatformFilter value={platform} onChange={setPlatform} counts={countBy(channels)} />
        <AddAccount brandId={brandId} onAdded={onAdded} />
      </div>
      {note && <p className="notice notice-info">{note}</p>}
      {shown.length === 0 && <p className="muted">Brak kont. Znajdź je wyszukiwarką powyżej albo dodaj link ręcznie.</p>}
      {shown.map((channel) => (
        <ChannelCard key={channel.id} brandId={brandId} channel={channel}
          canSync={canRefresh(channel, sources)}
          onChange={onChange} onRemoved={() => onRemoved(channel.id)} />
      ))}
    </section>
  );
}

const PLATFORM_CHOICES: [string, string][] = [
  ["", "Rozpoznaj z linku"], ["youtube", "YouTube"], ["instagram", "Instagram"], ["tiktok", "TikTok"],
  ["facebook", "Facebook"], ["linkedin", "LinkedIn"],
];

function AddAccount({ brandId, onAdded }: { brandId: string; onAdded: (c: Channel) => void }) {
  const [address, setAddress] = useState("");
  const [platform, setPlatform] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (address.trim().length < 2) return setError("Wklej link do profilu.");
    setBusy(true);
    setError("");
    try {
      onAdded(await api.addChannel(brandId, address, "competitor", platform));
      setAddress("");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <details className="add-account">
      <summary>Dodaj konto ręcznie</summary>
      <form onSubmit={submit} noValidate>
        <Field label="Link do profilu" value={address} onChange={setAddress} maxLength={300}
          placeholder="np. https://www.instagram.com/nazwa/" />
        <label className="field">
          <span className="field-label">Serwis</span>
          <select value={platform} onChange={(e) => setPlatform(e.target.value)}>
            {PLATFORM_CHOICES.map(([key, name]) => <option key={key} value={key}>{name}</option>)}
          </select>
        </label>
        {error && <ErrorNotice message={error} />}
        <Button type="submit" disabled={busy}>{busy ? "Dodaję…" : "Dodaj konto"}</Button>
      </form>
    </details>
  );
}

type CardProps = {
  brandId: string;
  channel: Channel;
  canSync: boolean;
  onChange: (channel: Channel) => void;
  onRemoved: () => void;
};

export function ChannelCard({ brandId, channel, canSync, onChange, onRemoved }: CardProps) {
  const { platforms } = useCatalog();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState("");

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <article className="card channel">
      <header className="channel-head">
        {channel.thumbnail_url && (
          <img src={channel.thumbnail_url} alt="" className="channel-avatar"
            onError={(event) => { event.currentTarget.hidden = true; }} />
        )}
        <div className="channel-name">
          <h3><Badge>{nameOf(platforms, channel.platform)}</Badge> {channel.title}</h3>
          <a href={profileUrl(channel)} target="_blank" rel="noreferrer">
            {channel.synced_at ? channel.handle || channel.external_id : "Otwórz profil"}
          </a>
        </div>
        {channel.synced_at && <dl className="channel-stats">
          <div><dt>Obserwujący</dt><dd>{formatCompact(channel.subscribers)}</dd></div>
          {channel.platform === "youtube" && <div><dt>Wyświetlenia</dt><dd>{formatCompact(channel.views)}</dd></div>}
          <div><dt>{channel.platform === "youtube" ? "Filmy" : "Posty"}</dt><dd>{formatNumber(channel.video_count)}</dd></div>
        </dl>}
      </header>

      {channel.error && <p className="notice notice-error">{channel.error}</p>}
      {error && <ErrorNotice message={error} />}

      <div className="row channel-actions">
        {channel.synced_at && (
          <Button variant="secondary" aria-expanded={open} onClick={() => setOpen(!open)}>
            {open ? "Ukryj materiały" : "Pokaż materiały"}
          </Button>
        )}
        {canSync && (
          <Button variant="quiet" disabled={busy}
            onClick={() => run(async () => onChange(await api.syncChannel(brandId, channel.id)))}>
            {busy ? "Odświeżam…" : "Odśwież"}
          </Button>
        )}
        {confirming ? (
          <>
            <span>Usunąć kanał i jego historię?</span>
            <Button variant="quiet" onClick={() => run(async () => { await api.removeChannel(brandId, channel.id); onRemoved(); })}>
              Tak, usuń
            </Button>
            <Button variant="quiet" onClick={() => setConfirming(false)}>Nie</Button>
          </>
        ) : (
          <Button variant="quiet" onClick={() => setConfirming(true)}>Usuń</Button>
        )}
        {channel.synced_at && <span className="muted synced">Dane z {formatDateTime(channel.synced_at)}</span>}
      </div>

      {open && <VideoTable brandId={brandId} channel={channel} />}
    </article>
  );
}

const SORTS: Record<string, { label: string; compare: (a: VideoRow, b: VideoRow) => number }> = {
  newest: { label: "Najnowsze", compare: (a, b) => b.published_at.localeCompare(a.published_at) },
  standout: { label: "Najlepsze względem mediany", compare: (a, b) => (b.vs_median ?? 0) - (a.vs_median ?? 0) },
  views: { label: "Najwięcej wyświetleń", compare: (a, b) => (b.views ?? -1) - (a.views ?? -1) },
};

function VideoTable({ brandId, channel }: { brandId: string; channel: Channel }) {
  const { data: videos, error } = useLoad(() => api.videos(brandId, channel.id), [brandId, channel.id, channel.synced_at]);
  const [sort, setSort] = useState("standout");

  if (error) return <ErrorNotice message={error} />;
  if (!videos) return <Loading />;
  if (videos.length === 0) return <p className="muted">Brak filmów do pokazania.</p>;

  const sorted = [...videos].sort(SORTS[sort].compare);

  return (
    <div className="videos">
      <div className="videos-toolbar">
        <p className="field-hint">
          Ostatnie materiały: {videos.length}. „Wynik” porównuje materiał z medianą konta, osobno krótkie formy
          (shorts, rolki) i pozostałe. Liczymy go z wyświetleń, a gdy serwis ich nie podaje (Instagram), z reakcji.
          Od {STANDOUT}× materiał wyraźnie się wyróżnia.
        </p>
        <label className="field sort">
          <span className="field-label">Kolejność</span>
          <select value={sort} onChange={(e) => setSort(e.target.value)}>
            {Object.entries(SORTS).map(([key, { label }]) => <option key={key} value={key}>{label}</option>)}
          </select>
        </label>
      </div>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Materiał</th>
              <th>Dodany</th>
              <th className="num">Wyświetlenia</th>
              <th className="num">Dziennie</th>
              <th className="num">Reakcje (zaangażowanie)</th>
              <th className="num">Wynik</th>
            </tr>
          </thead>
          <tbody>
            {sorted.map((video) => (
              <tr key={video.id}>
                <td>
                  <a href={video.url} target="_blank" rel="noreferrer">{video.title}</a>
                  {" "}<Badge>{KIND_LABELS[video.kind] ?? video.kind}</Badge>
                </td>
                <td>{formatDate(video.published_at)}</td>
                <td className="num">{formatNumber(video.views)}</td>
                <td className="num">{formatNumber(video.views_per_day)}</td>
                <td className="num">
                  {formatNumber((video.likes ?? 0) + (video.comments ?? 0))}
                  {video.engagement != null && <span className="muted"> ({video.engagement.toLocaleString("pl-PL")}%)</span>}
                </td>
                <td className="num">
                  {video.vs_median != null && video.vs_median >= STANDOUT
                    ? <Badge tone="ok">{formatRatio(video.vs_median)}</Badge>
                    : formatRatio(video.vs_median)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

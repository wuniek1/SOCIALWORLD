import { useState, type FormEvent } from "react";
import { api } from "../api";
import { nameOf, useCatalog } from "../catalog";
import { formatCompact, formatDate, formatDateTime, formatNumber, formatRatio } from "../format";
import { useLoad } from "../useLoad";
import type { Channel, VideoRow } from "../types";
import { countBy, PlatformFilter } from "./PlatformFilter";
import { Badge, Button, ChoiceGrid, ErrorNotice, Field, PageHeader, Loading } from "./ui";

const ROLES = [
  { key: "own", name: "Moje konto", hint: "Konto tej marki" },
  { key: "competitor", name: "Konkurencja", hint: "Konto, które chcesz mieć na oku" },
];
const STANDOUT = 3;
const PROFILE_URL: Record<string, (id: string) => string> = {
  youtube: (id) => `https://www.youtube.com/channel/${id}`,
  instagram: (id) => `https://www.instagram.com/${id}/`,
  tiktok: (id) => `https://www.tiktok.com/@${id}`,
  facebook: (id) => `https://www.facebook.com/${id}`,
  linkedin: (id) => `https://www.linkedin.com/company/${id}/`,
};

type WatchedProps = {
  brandId: string;
  channels: Channel[];
  youtubeConnected: boolean;
  onAdded: (channel: Channel) => void;
  onChange: (channel: Channel) => void;
  onReplace: (channels: Channel[]) => void;
  onRemoved: (id: number) => void;
};

export function WatchedAccounts({ brandId, channels, youtubeConnected, onAdded, onChange, onReplace, onRemoved }: WatchedProps) {
  const { platform_data } = useCatalog();
  const [platform, setPlatform] = useState("all");
  const [syncing, setSyncing] = useState(false);
  const [error, setError] = useState("");
  const shown = channels.filter((c) => platform === "all" || c.platform === platform);
  const note = platform_data.find((item) => item.key === platform)?.note;
  const hasYouTube = channels.some((c) => c.platform === "youtube");

  async function syncAll() {
    setSyncing(true);
    setError("");
    try {
      onReplace(await api.syncChannels(brandId));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSyncing(false);
    }
  }

  return (
    <section className="watched">
      <PageHeader title="Obserwowane konta" lead="Twoje konta i konkurencja, którą masz na oku."
        action={youtubeConnected && hasYouTube && (
          <Button variant="secondary" onClick={syncAll} disabled={syncing}>
            {syncing ? "Odświeżam…" : "Odśwież dane YouTube"}
          </Button>
        )} />
      {error && <ErrorNotice message={error} />}
      <div className="watched-toolbar">
        <PlatformFilter value={platform} onChange={setPlatform} counts={countBy(channels)} />
        <AddAccount brandId={brandId} onAdded={onAdded} />
      </div>
      {note && <p className="notice notice-info">{note}</p>}
      {shown.length === 0 && <p className="muted">Brak kont. Znajdź je wyszukiwarką powyżej albo dodaj link ręcznie.</p>}
      {ROLES.map((role) => {
        const list = shown.filter((channel) => channel.role === role.key);
        if (list.length === 0) return null;
        return (
          <div key={role.key}>
            <h3 className="section-title">{role.key === "own" ? "Moje konta" : "Konkurencja"} · {list.length}</h3>
            {list.map((channel) => (
              <ChannelCard key={channel.id} brandId={brandId} channel={channel}
                canSync={channel.platform === "youtube" && youtubeConnected}
                onChange={onChange} onRemoved={() => onRemoved(channel.id)} />
            ))}
          </div>
        );
      })}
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
  const [role, setRole] = useState("competitor");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (address.trim().length < 2) return setError("Wklej link do profilu.");
    setBusy(true);
    setError("");
    try {
      onAdded(await api.addChannel(brandId, address, role, platform));
      setAddress("");
      setRole("competitor");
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
        <ChoiceGrid options={ROLES} selected={[role]} multiple={false} onToggle={setRole} />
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

function ChannelCard({ brandId, channel, canSync, onChange, onRemoved }: CardProps) {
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
          <a href={PROFILE_URL[channel.platform](channel.external_id)} target="_blank" rel="noreferrer">
            {channel.platform === "youtube" ? channel.handle || channel.external_id : "Otwórz profil"}
          </a>
        </div>
        {channel.platform === "youtube" && <dl className="channel-stats">
          <div><dt>Subskrypcje</dt><dd>{formatCompact(channel.subscribers)}</dd></div>
          <div><dt>Wyświetlenia</dt><dd>{formatCompact(channel.views)}</dd></div>
          <div><dt>Filmy</dt><dd>{formatNumber(channel.video_count)}</dd></div>
        </dl>}
      </header>

      {channel.error && <p className="notice notice-error">{channel.error}</p>}
      {error && <ErrorNotice message={error} />}

      <div className="row channel-actions">
        {channel.platform === "youtube" && (
          <Button variant="secondary" aria-expanded={open} onClick={() => setOpen(!open)}>
            {open ? "Ukryj filmy" : "Pokaż filmy"}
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
  views: { label: "Najwięcej wyświetleń", compare: (a, b) => b.views - a.views },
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
          Ostatnie {videos.length} filmów. „Wynik” to wyświetlenia względem mediany kanału, liczone osobno
          dla Shorts i dłuższych filmów. Od {STANDOUT}× film wyraźnie się wyróżnia.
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
              <th>Film</th>
              <th>Dodany</th>
              <th className="num">Wyświetlenia</th>
              <th className="num">Dziennie</th>
              <th className="num">Reakcje</th>
              <th className="num">Wynik</th>
            </tr>
          </thead>
          <tbody>
            {sorted.map((video) => (
              <tr key={video.id}>
                <td>
                  <a href={video.url} target="_blank" rel="noreferrer">{video.title}</a>
                  {video.is_short && <> <Badge>Short</Badge></>}
                </td>
                <td>{formatDate(video.published_at)}</td>
                <td className="num">{formatNumber(video.views)}</td>
                <td className="num">{formatNumber(video.views_per_day)}</td>
                <td className="num">{video.engagement == null ? "—" : `${video.engagement.toLocaleString("pl-PL")}%`}</td>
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

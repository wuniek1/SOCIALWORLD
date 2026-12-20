import { useState, type FormEvent } from "react";
import { Link, useOutletContext, useSearchParams } from "react-router-dom";
import { api } from "../api";
import { nameOf, useCatalog } from "../catalog";
import { Discovery } from "../components/Discovery";
import type { BrandContext } from "../components/Layout";
import { Badge, Button, ChoiceGrid, ErrorNotice, Field, Loading, PageHeader } from "../components/ui";
import { formatCompact, formatDate, formatDateTime, formatNumber, formatRatio } from "../format";
import { useLoad } from "../useLoad";
import type { Channel, VideoRow } from "../types";

const ROLES = [
  { key: "own", name: "Moje konto", hint: "Konto tej marki" },
  { key: "competitor", name: "Konkurencja", hint: "Konto, z którym się porównujesz" },
];
const STANDOUT = 3;
const PLACEHOLDERS: Record<string, string> = {
  youtube: "np. https://www.youtube.com/@nazwakanalu",
  instagram: "np. https://www.instagram.com/nazwa/",
  tiktok: "np. https://www.tiktok.com/@nazwa",
  facebook: "np. https://www.facebook.com/nazwastrony",
  linkedin: "np. https://www.linkedin.com/company/nazwa/",
};

const PROFILE_URL: Record<string, (id: string) => string> = {
  youtube: (id) => `https://www.youtube.com/channel/${id}`,
  instagram: (id) => `https://www.instagram.com/${id}/`,
  tiktok: (id) => `https://www.tiktok.com/@${id}`,
  facebook: (id) => `https://www.facebook.com/${id}`,
  linkedin: (id) => `https://www.linkedin.com/company/${id}/`,
};

export function AnalysisPage() {
  const { brand, reload: reloadBrand } = useOutletContext<BrandContext>();
  const { platforms } = useCatalog();
  const [params, setParams] = useSearchParams();
  const { data, setData, error } = useLoad(
    () => Promise.all([api.channels(brand.id), api.integrations()]),
    [brand.id],
  );

  if (error) return <ErrorNotice message={error} />;
  if (!data) return <Loading />;
  const [channels, integrations] = data;
  const youtubeConnected = integrations.find((item) => item.provider === "youtube")?.status === "connected";

  const ordered = [...platforms].sort((a, b) =>
    Number(!brand.platforms.includes(a.key)) - Number(!brand.platforms.includes(b.key)));
  const active = params.get("serwis") ?? ordered[0].key;
  const setChannels = (next: Channel[]) => setData([next, integrations]);

  return (
    <>
      <PageHeader title="Analiza"
        lead="Twoje kanały i konkurencja w każdym serwisie osobno. Raport PDF z wnioskami pojawi się w wersji 0.8.4." />

      <div className="tabs" role="tablist" aria-label="Serwisy">
        {ordered.map((platform) => {
          const count = channels.filter((c) => c.platform === platform.key).length;
          return (
            <button key={platform.key} role="tab" aria-selected={active === platform.key}
              className={`tab ${active === platform.key ? "tab-active" : ""}`}
              onClick={() => setParams({ serwis: platform.key })}>
              {platform.name}
              {count > 0 && <span className="tab-count">{count}</span>}
            </button>
          );
        })}
      </div>

      <PlatformPanel key={active} platform={active} brandId={brand.id} youtubeConnected={youtubeConnected}
        channels={channels.filter((c) => c.platform === active)}
        onAdded={async (channel) => { setChannels([...channels, channel]); await reloadBrand(); }}
        onChange={(channel) => setChannels(channels.map((c) => (c.id === channel.id ? channel : c)))}
        onReplaceAll={(next) => setChannels([...channels.filter((c) => c.platform !== active), ...next])}
        onRemoved={async (id) => { setChannels(channels.filter((c) => c.id !== id)); await reloadBrand(); }} />
    </>
  );
}

type PanelProps = {
  platform: string;
  brandId: string;
  youtubeConnected: boolean;
  channels: Channel[];
  onAdded: (channel: Channel) => void;
  onChange: (channel: Channel) => void;
  onReplaceAll: (channels: Channel[]) => void;
  onRemoved: (id: number) => void;
};

function PlatformPanel({ platform, brandId, youtubeConnected, channels, onAdded, onChange, onReplaceAll, onRemoved }: PanelProps) {
  const { platforms, platform_data } = useCatalog();
  const data = platform_data.find((item) => item.key === platform)!;
  const name = nameOf(platforms, platform);
  const isYouTube = platform === "youtube";
  const canAdd = !isYouTube || youtubeConnected;
  const [syncing, setSyncing] = useState(false);
  const [error, setError] = useState("");

  async function syncAll() {
    setSyncing(true);
    setError("");
    try {
      onReplaceAll((await api.syncChannels(brandId)).filter((c) => c.platform === platform));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSyncing(false);
    }
  }

  return (
    <>
      {isYouTube && !youtubeConnected && (
        <p className="notice notice-warn">
          Żeby pobierać dane z YouTube, podłącz klucz w <Link to="/ustawienia">Integracjach</Link>.
        </p>
      )}
      {data.note && <p className="notice notice-info">{data.note}</p>}
      {error && <ErrorNotice message={error} />}

      {canAdd && (
        <AddChannel brandId={brandId} platform={platform} platformName={name}
          hasOwn={channels.some((c) => c.role === "own")} onAdded={onAdded} />
      )}

      {ROLES.map((role) => {
        const list = channels.filter((channel) => channel.role === role.key);
        if (list.length === 0) return null;
        return (
          <section key={role.key}>
            <div className="section-head">
              <h2 className="section-title">{role.key === "own" ? `Twoje konta · ${name}` : `Konkurencja · ${name}`}</h2>
              {isYouTube && youtubeConnected && role.key === "own" && (
                <Button variant="secondary" onClick={syncAll} disabled={syncing}>
                  {syncing ? "Odświeżam…" : "Odśwież wszystkie"}
                </Button>
              )}
            </div>
            {list.map((channel) => (
              <ChannelCard key={channel.id} brandId={brandId} channel={channel} canSync={isYouTube && youtubeConnected}
                onChange={onChange} onRemoved={() => onRemoved(channel.id)} />
            ))}
          </section>
        );
      })}

      {isYouTube && youtubeConnected && <Discovery brandId={brandId} onAdded={onAdded} />}
    </>
  );
}

type AddProps = { brandId: string; platform: string; platformName: string; hasOwn: boolean; onAdded: (c: Channel) => void };

function AddChannel({ brandId, platform, platformName, hasOwn, onAdded }: AddProps) {
  const [address, setAddress] = useState("");
  const [role, setRole] = useState(hasOwn ? "competitor" : "own");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (address.trim().length < 2) return setError("Wklej link do profilu albo @nazwę.");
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
    <form className="card" onSubmit={submit} noValidate>
      <h2>Dodaj konto · {platformName}</h2>
      <ChoiceGrid options={ROLES} selected={[role]} multiple={false} onToggle={setRole} />
      <Field label="Link do profilu lub @nazwa" value={address} onChange={setAddress}
        placeholder={PLACEHOLDERS[platform]} maxLength={300} />
      {error && <ErrorNotice message={error} />}
      <Button type="submit" disabled={busy}>{busy ? "Dodaję…" : "Dodaj konto"}</Button>
    </form>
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
          <h3>{channel.title}</h3>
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

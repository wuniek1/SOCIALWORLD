import { useState, type FormEvent } from "react";
import { Link, useOutletContext } from "react-router-dom";
import { api } from "../api";
import type { BrandContext } from "../components/Layout";
import { Badge, Button, ChoiceGrid, ErrorNotice, Field, Loading, PageHeader } from "../components/ui";
import { formatCompact, formatDate, formatDateTime, formatNumber, formatRatio } from "../format";
import { useLoad } from "../useLoad";
import type { Channel, VideoRow } from "../types";

const ROLES = [
  { key: "own", name: "Mój kanał", hint: "Kanał tej marki" },
  { key: "competitor", name: "Konkurencja", hint: "Kanał, z którym się porównujesz" },
];
const STANDOUT = 3;

export function AnalysisPage() {
  const { brand, reload: reloadBrand } = useOutletContext<BrandContext>();
  const { data, setData, error } = useLoad(
    () => Promise.all([api.channels(brand.id), api.integrations()]),
    [brand.id],
  );
  const [actionError, setActionError] = useState("");
  const [syncing, setSyncing] = useState(false);

  if (error) return <ErrorNotice message={error} />;
  if (!data) return <Loading />;
  const [channels, integrations] = data;
  const connected = integrations.find((item) => item.provider === "youtube")?.status === "connected";

  const setChannels = (next: Channel[]) => setData([next, integrations]);
  const replace = (channel: Channel) => setChannels(channels.map((c) => (c.id === channel.id ? channel : c)));

  async function syncAll() {
    setSyncing(true);
    setActionError("");
    try {
      setChannels(await api.syncChannels(brand.id));
    } catch (e) {
      setActionError((e as Error).message);
    } finally {
      setSyncing(false);
    }
  }

  return (
    <>
      <PageHeader title="Analiza" lead="Twoje kanały i konkurencja w liczbach. Raport PDF z wnioskami pojawi się w wersji 0.8.3."
        action={channels.length > 0 && connected && (
          <Button variant="secondary" onClick={syncAll} disabled={syncing}>
            {syncing ? "Odświeżam…" : "Odśwież wszystkie"}
          </Button>
        )} />

      {!connected && (
        <p className="notice notice-warn">
          Żeby pobierać dane, podłącz YouTube w <Link to="/ustawienia">Integracjach</Link>.
        </p>
      )}
      {actionError && <ErrorNotice message={actionError} />}

      {connected && (
        <AddChannel brandId={brand.id} hasOwn={channels.some((c) => c.role === "own")}
          onAdded={async (channel) => { setChannels([...channels, channel]); await reloadBrand(); }} />
      )}

      {ROLES.map((role) => {
        const list = channels.filter((channel) => channel.role === role.key);
        if (list.length === 0) return null;
        return (
          <section key={role.key}>
            <h2 className="section-title">{role.key === "own" ? "Twoje kanały" : "Konkurencja"}</h2>
            {list.map((channel) => (
              <ChannelCard key={channel.id} brandId={brand.id} channel={channel} canSync={connected}
                onChange={replace}
                onRemoved={async () => { setChannels(channels.filter((c) => c.id !== channel.id)); await reloadBrand(); }} />
            ))}
          </section>
        );
      })}
    </>
  );
}

function AddChannel({ brandId, hasOwn, onAdded }: { brandId: string; hasOwn: boolean; onAdded: (c: Channel) => void }) {
  const [address, setAddress] = useState("");
  const [role, setRole] = useState(hasOwn ? "competitor" : "own");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (address.trim().length < 2) return setError("Wklej link do kanału albo @nazwę.");
    setBusy(true);
    setError("");
    try {
      onAdded(await api.addChannel(brandId, address, role));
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
      <h2>Dodaj kanał YouTube</h2>
      <ChoiceGrid options={ROLES} selected={[role]} multiple={false} onToggle={setRole} />
      <Field label="Link do kanału lub @nazwa" value={address} onChange={setAddress}
        placeholder="np. https://www.youtube.com/@nazwakanalu" maxLength={300} />
      {error && <ErrorNotice message={error} />}
      <Button type="submit" disabled={busy}>{busy ? "Pobieram dane…" : "Dodaj kanał"}</Button>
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
          <a href={`https://www.youtube.com/channel/${channel.external_id}`} target="_blank" rel="noreferrer">
            {channel.handle || channel.external_id}
          </a>
        </div>
        <dl className="channel-stats">
          <div><dt>Subskrypcje</dt><dd>{formatCompact(channel.subscribers)}</dd></div>
          <div><dt>Wyświetlenia</dt><dd>{formatCompact(channel.views)}</dd></div>
          <div><dt>Filmy</dt><dd>{formatNumber(channel.video_count)}</dd></div>
        </dl>
      </header>

      {channel.error && <p className="notice notice-error">{channel.error}</p>}
      {error && <ErrorNotice message={error} />}

      <div className="row channel-actions">
        <Button variant="secondary" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? "Ukryj filmy" : "Pokaż filmy"}
        </Button>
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

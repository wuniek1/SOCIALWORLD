import { useState } from "react";
import { api } from "../api";
import { APIFY_COST_HINT, OTHER, profileUrl, refreshCost } from "../accounts";
import { nameOf, useCatalog } from "../catalog";
import { formatCompact, formatDate, formatDateTime, formatNumber, formatRatio } from "../format";
import { useLoad } from "../useLoad";
import type { Channel, ChannelTrend, VideoRow } from "../types";
import { AccountAvatar } from "./AccountAvatar";
import { Bar, Sparkline } from "./charts";
import { AccountConnection } from "./AccountConnection";
import { Badge, Button, ConfirmButton, Drawer, ErrorNotice, Hint, Loading } from "./ui";

const STANDOUT = 3;
const KIND_LABELS: Record<string, string> = {
  short: "Short", reel: "Rolka", carousel: "Karuzela", image: "Zdjęcie", post: "Post", video: "Wideo",
};

type Props = {
  brandId: string;
  channel: Channel;
  trend?: ChannelTrend;
  canSync: boolean;
  canPublish?: boolean;
  onRefreshed: () => Promise<void>;
  onRemoved: () => void;
  onClose: () => void;
};

/** Szczegóły jednego konta: liczby, przebieg i ostatnie materiały. */
export function AccountDrawer({ brandId, channel, trend, canSync, canPublish = false, onRefreshed, onRemoved, onClose }: Props) {
  const { platforms, platform_data } = useCatalog();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const note = platform_data.find((item) => item.key === channel.platform)?.note;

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
    <Drawer wide onClose={onClose} label={`Konto ${channel.title}`} title={channel.title || channel.external_id}
      avatar={<AccountAvatar brandId={brandId} kind="channel" account={channel} name={channel.title} />}
      kicker={<>{nameOf([...platforms, OTHER], channel.platform)}
        {" · "}<a href={profileUrl(channel)} target="_blank" rel="noreferrer">{channel.handle || "Otwórz profil"}</a></>}
      footer={
        <>
          {canSync && (
            <Button variant="secondary" disabled={busy}
              onClick={() => run(async () => { await api.syncChannel(brandId, channel.id); await onRefreshed(); })}>
              {busy ? "Odświeżam…" : "Odśwież dane"}
            </Button>
          )}
          {canSync && refreshCost([channel]) > 0 && <Hint><p>{APIFY_COST_HINT}</p></Hint>}
          <ConfirmButton label="Usuń konto" question="Usunąć konto i jego historię?" disabled={busy || Boolean(channel.zernio_id)}
            onConfirm={() => run(async () => { await api.removeChannels(brandId, [channel.id]); onRemoved(); })} />
        </>
      }>
      {channel.error && <ErrorNotice message={channel.error} />}
      {error && <ErrorNotice message={error} />}
      {channel.role === "own" && channel.platform !== OTHER.key && (
        <AccountConnection brandId={brandId} channel={channel} canPublish={canPublish} onChanged={onRefreshed} />
      )}
      {channel.synced_at ? (
        <>
          <dl className="stats">
            <div><dt>Obserwujący</dt><dd>{formatCompact(channel.subscribers)}</dd></div>
            <div><dt>30 dni</dt><dd><Growth value={trend?.growth ?? null} /></dd></div>
            {channel.platform === "youtube" && <div><dt>Wyświetlenia</dt><dd>{formatCompact(channel.views)}</dd></div>}
            <div><dt>{channel.platform === "youtube" ? "Filmy" : "Posty"}</dt><dd>{formatNumber(channel.video_count)}</dd></div>
            {trend && trend.history.length > 1 && (
              <div className="stats-chart"><dt>Obserwujący, 90 dni</dt>
                <dd><Sparkline values={trend.history} width={190} height={44} label={historyLabel(trend.history)} /></dd></div>
            )}
          </dl>
          <p className="muted small">Dane z {formatDateTime(channel.synced_at)}.{note && ` ${note}`}</p>
          <Materials brandId={brandId} channel={channel} />
        </>
      ) : <p className="muted">{canSync ? "Nie ma jeszcze danych tego konta. Odśwież je przyciskiem na dole." : note || "Nie ma jeszcze danych tego konta. Podłącz źródło danych w Integracjach."}</p>}
    </Drawer>
  );
}

export const historyLabel = (history: number[]) =>
  `Obserwujący: z ${formatNumber(history[0])} do ${formatNumber(history[history.length - 1])} w ciągu 90 dni`;

export function Growth({ value }: { value: number | null }) {
  if (value === null) return <span className="muted">—</span>;
  const sign = value > 0 ? "+" : value < 0 ? "−" : "";
  return <span className={value > 0 ? "growth-up" : value < 0 ? "growth-down" : ""}>{sign}{Math.abs(value).toLocaleString("pl-PL")}%</span>;
}

const SORTS: Record<string, { label: string; compare: (a: VideoRow, b: VideoRow) => number }> = {
  standout: { label: "Najlepsze względem mediany", compare: (a, b) => (b.vs_median ?? 0) - (a.vs_median ?? 0) },
  newest: { label: "Najnowsze", compare: (a, b) => b.published_at.localeCompare(a.published_at) },
  views: { label: "Najwięcej wyświetleń", compare: (a, b) => (b.views ?? -1) - (a.views ?? -1) },
};

function Materials({ brandId, channel }: { brandId: string; channel: Channel }) {
  const { data: videos, error } = useLoad(() => api.videos(brandId, channel.id), [brandId, channel.id, channel.synced_at]);
  const [sort, setSort] = useState("standout");

  if (error) return <ErrorNotice message={error} />;
  if (!videos) return <Loading />;
  if (videos.length === 0) return <p className="muted">Brak materiałów do pokazania.</p>;
  const sorted = [...videos].sort(SORTS[sort].compare);
  const best = Math.max(...videos.map((video) => video.vs_median ?? 0));

  return (
    <section>
      <div className="section-head">
        <div className="title-row">
          <h3>Ostatnie materiały ({videos.length})</h3>
          <Hint>
            <p>„Wynik” porównuje materiał z medianą konta, osobno krótkie formy (shorts, rolki) i pozostałe. Liczymy go
              z wyświetleń, a gdy serwis ich nie podaje (Instagram), z reakcji. Od {STANDOUT}× materiał wyraźnie się wyróżnia.</p>
          </Hint>
        </div>
        <select className="select-small" aria-label="Kolejność" value={sort} onChange={(e) => setSort(e.target.value)}>
          {Object.entries(SORTS).map(([key, { label }]) => <option key={key} value={key}>{label}</option>)}
        </select>
      </div>
      <ul className="material-list">
        {sorted.map((video) => (
          <li key={video.id}>
            <div className="material-main">
              <a href={video.url} target="_blank" rel="noreferrer" title={video.title}>{video.title}</a>
              <span className="muted small">
                {KIND_LABELS[video.kind] ?? video.kind} · {formatDate(video.published_at)}
                {video.views !== null && <> · {formatCompact(video.views)} wyświetleń ({formatCompact(video.views_per_day)} dziennie)</>}
                {" · "}{formatCompact((video.likes ?? 0) + (video.comments ?? 0))} reakcji
                {video.engagement !== null && ` (${video.engagement.toLocaleString("pl-PL")}%)`}
              </span>
            </div>
            {(video.vs_median ?? 0) >= STANDOUT ? <Badge tone="ok">Wyróżnia się</Badge> : <span />}
            <Bar value={video.vs_median ?? 0} max={best} text={formatRatio(video.vs_median)} />
          </li>
        ))}
      </ul>
    </section>
  );
}

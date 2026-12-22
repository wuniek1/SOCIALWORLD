import { useMemo, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../api";
import { APIFY_COST_HINT, canRefresh, refreshCost } from "../accounts";
import { useCatalog } from "../catalog";
import { formatCompact, formatDate, formatNumber, formatUsd } from "../format";
import type { Channel, ChannelTrend, DataSources } from "../types";
import { AccountAvatar } from "./AccountAvatar";
import { AccountDrawer, Growth, historyLabel } from "./AccountDrawer";
import { Sparkline } from "./charts";
import { Icon } from "./Icon";
import { countBy, PlatformFilter } from "./PlatformFilter";
import { Button, ConfirmButton, ErrorNotice, Field, IconButton, Popover } from "./ui";

const PAGE = 50;

type Row = Channel & { trend?: ChannelTrend };
type SortKey = "title" | "subscribers" | "growth" | "recent" | "synced_at";
const SORT: Record<SortKey, (row: Row) => string | number | null> = {
  title: (row) => row.title.toLocaleLowerCase("pl"),
  subscribers: (row) => row.subscribers,
  growth: (row) => row.trend?.growth ?? null,
  recent: (row) => (row.synced_at ? row.trend?.recent ?? null : null),
  synced_at: (row) => row.synced_at,
};
const COLUMNS: [SortKey, string, boolean][] = [
  ["title", "Konto", false], ["subscribers", "Obserwujący", true], ["growth", "Zmiana, 30 dni", true],
  ["recent", "Materiały, 30 dni", true], ["synced_at", "Dane z", true],
];

/** Kolejność wierszy; konta bez wartości zawsze na końcu. */
function sortRows(rows: Row[], key: SortKey, descending: boolean): Row[] {
  const value = SORT[key];
  return [...rows].sort((a, b) => {
    const [x, y] = [value(a), value(b)];
    if (x === null || y === null) return Number(x === null) - Number(y === null);
    const order = typeof x === "string" ? x.localeCompare(String(y), "pl") : x - Number(y);
    return descending ? -order : order;
  });
}

type Props = {
  brandId: string;
  channels: Channel[];
  trends: Record<number, ChannelTrend>;
  sources: DataSources;
  onAdded: (channel: Channel) => void;
  /** Dane kont się zmieniły: wczytaj listę i przebiegi na nowo. */
  onRefreshed: () => Promise<void>;
  onRemoved: (ids: number[]) => void;
};

/** Obserwowane konta w jednej tabeli: szukanie, filtr serwisu, sortowanie i strony po 50, także przy tysiącach kont. */
export function WatchedAccounts({ brandId, channels, trends, sources, onAdded, onRefreshed, onRemoved }: Props) {
  const [params] = useSearchParams();
  const [platform, setPlatform] = useState("all");
  const [onlyBroken, setOnlyBroken] = useState(params.has("bledy"));
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<{ key: SortKey; descending: boolean }>({ key: "subscribers", descending: true });
  const [page, setPage] = useState(0);
  const [chosen, setChosen] = useState<ReadonlySet<number>>(new Set());
  const [opened, setOpened] = useState<number | null>(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notes, setNotes] = useState<string[]>([]);

  const rows = useMemo(() => {
    const text = query.trim().toLocaleLowerCase("pl");
    const matching = channels.filter((channel) => (platform === "all" || channel.platform === platform) && (!onlyBroken || channel.error)
      && (!text || `${channel.title} ${channel.handle}`.toLocaleLowerCase("pl").includes(text)));
    return sortRows(matching.map((channel) => ({ ...channel, trend: trends[channel.id] })), sort.key, sort.descending);
  }, [channels, trends, platform, onlyBroken, query, sort]);

  const pages = Math.max(1, Math.ceil(rows.length / PAGE));
  const current = Math.min(page, pages - 1);
  const shown = rows.slice(current * PAGE, (current + 1) * PAGE);
  const selected = rows.filter((row) => chosen.has(row.id));
  const targets = (selected.length ? selected : rows).filter((channel) => canRefresh(channel, sources));
  const broken = channels.filter((channel) => channel.error).length;
  const account = channels.find((channel) => channel.id === opened);

  function choose(ids: number[], on: boolean) {
    const next = new Set(chosen);
    ids.forEach((id) => (on ? next.add(id) : next.delete(id)));
    setChosen(next);
  }

  function filter(change: () => void) {
    change();
    setPage(0);
    setChosen(new Set());
  }

  async function run(label: string, action: () => Promise<void>) {
    setBusy(label);
    setError("");
    setNotes([]);
    try {
      await action();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy("");
    }
  }

  const refresh = () => run("Pobieram dane… to potrwa do kilku minut", async () => {
    const { notes: remarks } = await api.syncChannels(brandId, "competitor", targets.map((channel) => channel.id));
    await onRefreshed();
    setNotes(remarks);
  });
  const remove = () => run("Usuwam…", async () => {
    const ids = selected.map((channel) => channel.id);
    await api.removeChannels(brandId, ids);
    setChosen(new Set());
    onRemoved(ids);
  });

  return (
    <section>
      <div className="toolbar">
        <input type="search" className="search-input" placeholder="Szukaj konta" aria-label="Szukaj konta" value={query}
          onChange={(e) => filter(() => setQuery(e.target.value))} />
        <span className="toolbar-end">
          {targets.length > 0 && (
            <Popover align="right" className="button button-secondary" label={<><Icon name="refresh" size={16} /> Odśwież dane</>}>
              {(close) => (
                <>
                  <p><strong>{selected.length ? "Zaznaczone konta" : "Konta z listy"}: {formatNumber(targets.length)}</strong></p>
                  <p>Koszt w Apify: ok. {formatUsd(refreshCost(targets))}. YouTube jest bezpłatny.</p>
                  <p className="muted small">{APIFY_COST_HINT}</p>
                  <Button disabled={Boolean(busy)} onClick={() => { close(); refresh(); }}>Odśwież</Button>
                </>
              )}
            </Popover>
          )}
          <Popover align="right" className="button button-primary" label={<><Icon name="plus" size={16} /> Dodaj konto</>}>
            <AddAccount brandId={brandId} onAdded={onAdded} />
          </Popover>
        </span>
      </div>
      <div className="toolbar">
        <PlatformFilter value={platform} onChange={(key) => filter(() => setPlatform(key))} counts={countBy(channels)} />
        {(broken > 0 || onlyBroken) && (
          <button type="button" className={`chip${onlyBroken ? " chip-on" : ""}`} aria-pressed={onlyBroken}
            onClick={() => filter(() => setOnlyBroken(!onlyBroken))}>! Bez nowych danych <span className="chip-count">{formatNumber(broken)}</span></button>
        )}
      </div>
      {busy && <p className="notice notice-info" role="status">{busy}</p>}
      {error && <ErrorNotice message={error} />}
      {notes.map((note) => <p key={note} className="notice notice-info">{note}</p>)}

      {selected.length > 0 && (
        <div className="selection" role="status">
          <strong>Zaznaczone: {formatNumber(selected.length)}</strong>
          {selected.length < rows.length && (
            <Button variant="quiet" onClick={() => choose(rows.map((row) => row.id), true)}>Zaznacz wszystkie {formatNumber(rows.length)}</Button>
          )}
          <Button variant="quiet" onClick={() => setChosen(new Set())}>Odznacz</Button>
          <ConfirmButton label="Usuń zaznaczone" question={`Usunąć konta (${selected.length}) i ich historię?`} disabled={Boolean(busy)}
            onConfirm={remove} />
        </div>
      )}

      {rows.length === 0 ? (
        <p className="empty">{channels.length ? "Żadne konto nie pasuje. Zmień wyszukiwanie albo serwis."
          : "Nie obserwujesz jeszcze żadnego konta. Znajdź je w „Szukaj konkurencji” albo dodaj link."}</p>
      ) : (
        <div className="table-card">
          <table className="data-table">
            <thead>
              <tr>
                <th className="cell-check">
                  <input type="checkbox" aria-label="Zaznacz konta na tej stronie" checked={shown.every((row) => chosen.has(row.id))}
                    onChange={(e) => choose(shown.map((row) => row.id), e.target.checked)} />
                </th>
                {COLUMNS.map(([key, label, numeric]) => (
                  <th key={key} className={numeric ? "num" : ""}
                    aria-sort={sort.key === key ? (sort.descending ? "descending" : "ascending") : undefined}>
                    <button type="button" className="sort-button" onClick={() => {
                      setSort({ key, descending: sort.key === key ? !sort.descending : numeric });
                      setPage(0);
                    }}>{label}<span aria-hidden>{sort.key === key ? (sort.descending ? " ↓" : " ↑") : ""}</span></button>
                  </th>
                ))}
                <th>Przebieg, 90 dni</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((row) => (
                <tr key={row.id} className={chosen.has(row.id) ? "row-chosen" : ""} onClick={() => setOpened(row.id)}>
                  <td className="cell-check" onClick={(e) => e.stopPropagation()}>
                    <input type="checkbox" aria-label={`Zaznacz ${row.title}`} checked={chosen.has(row.id)}
                      onChange={(e) => choose([row.id], e.target.checked)} />
                  </td>
                  <td>
                    <span className="account-cell">
                      <AccountAvatar brandId={brandId} kind="channel" account={row} name={row.title} />
                      <span>
                        <button type="button" className="row-open clamp-1" title={row.title}>{row.title || row.external_id}</button>
                        {row.error ? <span className="status-error small clamp-1" title={row.error}>! {row.error}</span>
                          : <span className="muted small clamp-1">{row.handle}</span>}
                      </span>
                    </span>
                  </td>
                  <td className="num"><strong>{row.synced_at ? formatCompact(row.subscribers) : "—"}</strong></td>
                  <td className="num"><Growth value={row.trend?.growth ?? null} /></td>
                  <td className="num">{row.synced_at ? row.trend?.recent ?? 0 : "—"}</td>
                  <td className="num muted">{row.synced_at ? formatDate(row.synced_at) : "brak danych"}</td>
                  <td><Sparkline values={row.trend?.history ?? []} label={historyLabel(row.trend?.history ?? [0])} /></td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="pager">
            <span className="muted">
              {formatNumber(current * PAGE + 1)}–{formatNumber(current * PAGE + shown.length)} z {formatNumber(rows.length)}
            </span>
            {pages > 1 && (
              <span className="row">
                <IconButton icon="left" label="Poprzednia strona" disabled={current === 0} onClick={() => setPage(current - 1)} />
                <span>{current + 1} / {pages}</span>
                <IconButton icon="right" label="Następna strona" disabled={current === pages - 1} onClick={() => setPage(current + 1)} />
              </span>
            )}
          </div>
        </div>
      )}

      {account && (
        <AccountDrawer brandId={brandId} channel={account} trend={trends[account.id]} canSync={canRefresh(account, sources)}
          onRefreshed={onRefreshed} onClose={() => setOpened(null)}
          onRemoved={() => { setOpened(null); choose([account.id], false); onRemoved([account.id]); }} />
      )}
    </section>
  );
}

function AddAccount({ brandId, onAdded }: { brandId: string; onAdded: (c: Channel) => void }) {
  const { platforms } = useCatalog();
  const [address, setAddress] = useState("");
  const [platform, setPlatform] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState({ text: "", error: false });

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (address.trim().length < 2) return setMessage({ text: "Wklej link do profilu.", error: true });
    setBusy(true);
    try {
      const channel = await api.addChannel(brandId, address, "competitor", platform);
      onAdded(channel);
      setAddress("");
      setMessage({ text: `Dodano: ${channel.title || channel.external_id}`, error: false });
    } catch (e) {
      setMessage({ text: (e as Error).message, error: true });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate>
      <Field label="Link do profilu" value={address} onChange={setAddress} maxLength={300} autoFocus
        placeholder="np. https://www.instagram.com/nazwa/" />
      <label className="field">
        <span className="field-label">Serwis</span>
        <select value={platform} onChange={(e) => setPlatform(e.target.value)}>
          <option value="">Rozpoznaj z linku</option>
          {platforms.map((item) => <option key={item.key} value={item.key}>{item.name}</option>)}
        </select>
      </label>
      {message.text && <p className={message.error ? "status-error" : "status-ok"} role="status">{message.text}</p>}
      <Button type="submit" disabled={busy}>{busy ? "Dodaję…" : "Dodaj konto"}</Button>
    </form>
  );
}

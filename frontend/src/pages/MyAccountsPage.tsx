import { useState, type FormEvent } from "react";
import { Link, useOutletContext } from "react-router-dom";
import { api } from "../api";
import { canRefresh, OTHER } from "../accounts";
import { useCatalog } from "../catalog";
import { AccountAvatar } from "../components/AccountAvatar";
import { AccountDrawer, Growth, historyLabel } from "../components/AccountDrawer";
import { Sparkline } from "../components/charts";
import { Icon } from "../components/Icon";
import type { BrandContext } from "../components/Layout";
import { useOnNotification } from "../components/Notifications";
import { PlatformMark } from "../components/PlatformMark";
import { Button, ErrorNotice, Field, Loading, PageHeader } from "../components/ui";
import { formatCompact } from "../format";
import { useLoad } from "../useLoad";
import type { Channel, ChannelTrend, DataSources } from "../types";

export function MyAccountsPage() {
  const { brand } = useOutletContext<BrandContext>();
  const { platforms, platform_data } = useCatalog();
  const { data, error, reload } = useLoad(
    () => Promise.all([api.channels(brand.id, "own"), api.channelTrends(brand.id), api.integrations()]),
    [brand.id],
  );
  const [opened, setOpened] = useState<number | null>(null);
  useOnNotification("refresh", brand.id, reload);

  if (error) return <ErrorNotice message={error} />;
  if (!data) return <Loading />;
  const [accounts, trends, integrations] = data;
  const connected = (provider: string) => integrations.find((item) => item.provider === provider)?.status === "connected";
  const sources: DataSources = { youtube: connected("youtube"), apify: connected("apify") };
  const used = new Set([...brand.platforms, ...accounts.map((account) => account.platform)]);
  const missing = platforms.filter((p) => !accounts.some((account) => account.platform === p.key))
    .sort((a, b) => Number(used.has(b.key)) - Number(used.has(a.key)));
  const account = accounts.find((item) => item.id === opened);
  const isAutomatic = (platform: string) => platform_data.some((item) => item.key === platform && item.automatic);
  const withoutData = accounts.some((item) => isAutomatic(item.platform) && !canRefresh(item, sources));

  return (
    <>
      <PageHeader title="Moje konta" lead="Profile tej marki. Na nie publikujesz i z nich wracają wyniki." />
      {withoutData && (
        <p className="notice notice-info">
          Statystyki włączysz w <Link to="../ustawienia">Integracjach</Link>: kluczem YouTube dla kanału, tokenem Apify
          dla Instagrama, TikToka i Facebooka.
        </p>
      )}
      <div className="account-grid">
        {accounts.map((item) => (
          <AccountTile key={item.id} brandId={brand.id} account={item} isAutomatic={isAutomatic(item.platform)}
            trend={trends[item.id]} onOpen={() => setOpened(item.id)} />
        ))}
        {missing.map((platform) => (
          <AddTile key={platform.key} brandId={brand.id} platform={platform} onAdded={reload} />
        ))}
        <AddTile brandId={brand.id} onAdded={reload} />
      </div>
      {account && (
        <AccountDrawer brandId={brand.id} channel={account} trend={trends[account.id]} canSync={canRefresh(account, sources)} canPublish={connected("zernio")}
          onRefreshed={reload} onClose={() => setOpened(null)} onRemoved={() => { setOpened(null); reload(); }} />
      )}
    </>
  );
}

function AccountTile({ brandId, account, isAutomatic, trend, onOpen }: {
  brandId: string; account: Channel; isAutomatic: boolean; trend?: ChannelTrend; onOpen: () => void;
}) {
  return (
    <button type="button" className="tile account-tile" onClick={onOpen} aria-label={`${account.title}: szczegóły konta`}>
      <AccountAvatar brandId={brandId} kind="channel" account={account} name={account.title} />
      <span className="row-main">
        <strong className="clamp-1">{account.title || account.external_id}{account.zernio_id && <span className="connected-mark" title="Połączone do publikacji" aria-label="Połączone do publikacji"> ✓</span>}</strong>
        <span className={`small ${account.error ? "status-error" : "muted"} clamp-1`}>{account.error || account.handle || account.external_id}</span>
      </span>
      {account.synced_at ? (
        <>
          <span className="account-number"><strong>{formatCompact(account.subscribers)}</strong> <Growth value={trend?.growth ?? null} /></span>
          <Sparkline values={trend?.history ?? []} width={100} height={30} label={historyLabel(trend?.history ?? [0])} />
        </>
      ) : <span className="muted small account-number">{isAutomatic ? "Bez danych" : "Wyniki wpisujesz w High Tide"}</span>}
    </button>
  );
}

/** Dodawanie konta: kafelek brakującego serwisu albo, bez wskazania, dowolny serwis (kolejne konto lub „Inne konto”). */
function AddTile({ brandId, platform, onAdded }: { brandId: string; platform?: { key: string; name: string }; onAdded: () => Promise<void> }) {
  const { platforms } = useCatalog();
  const [open, setOpen] = useState(false);
  const [service, setService] = useState(platform?.key ?? platforms[0].key);
  const [name, setName] = useState("");
  const [address, setAddress] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const other = service === OTHER.key;

  async function add(event: FormEvent) {
    event.preventDefault();
    if (other && name.trim().length < 2) return setError("Nazwij konto, np. „Blog” albo „Threads”.");
    if (address.trim().length < 2) return setError("Wklej link do konta.");
    setBusy(true);
    setError("");
    try {
      await api.addChannel(brandId, address, "own", service, name);
      await onAdded();
      setOpen(false);
      setName("");
      setAddress("");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (!open) {
    return (
      <button type="button" className="tile tile-empty account-tile" onClick={() => setOpen(true)}>
        {platform ? <PlatformMark platform={platform.key} /> : <span className="add-mark" aria-hidden><Icon name="plus" size={16} /></span>}
        <span className="row-main">
          <strong>{platform?.name ?? "Kolejne konto"}</strong>
          <span className="muted small">{platform ? "+ Dodaj konto" : "Drugi profil, blog, Threads…"}</span>
        </span>
      </button>
    );
  }
  return (
    <form className="tile tile-empty" onSubmit={add} noValidate>
      {!platform && (
        <label className="field">
          <span className="field-label">Serwis</span>
          <select value={service} onChange={(e) => { setService(e.target.value); setError(""); }}>
            {[...platforms, OTHER].map((item) => <option key={item.key} value={item.key}>{item.name}</option>)}
          </select>
        </label>
      )}
      {other && <Field label="Nazwa" value={name} onChange={setName} maxLength={60} placeholder="np. Blog, Threads, Newsletter" />}
      <Field label={platform ? `Link do konta: ${platform.name}` : "Link do konta"} value={address} onChange={setAddress} maxLength={300}
        hint={other ? "Bez automatycznych statystyk: wyniki publikacji wpiszesz w High Tide." : undefined} autoFocus={Boolean(platform)} />
      {error && <p className="status-error">{error}</p>}
      <div className="row">
        <Button type="submit" disabled={busy}>{busy ? "Dodaję…" : "Dodaj"}</Button>
        <Button type="button" variant="quiet" onClick={() => setOpen(false)}>Anuluj</Button>
      </div>
    </form>
  );
}

import { useState, type FormEvent } from "react";
import { Link, useOutletContext } from "react-router-dom";
import { api } from "../api";
import { canRefresh } from "../accounts";
import { useCatalog } from "../catalog";
import { AccountAvatar } from "../components/AccountAvatar";
import { AccountDrawer, Growth, historyLabel } from "../components/AccountDrawer";
import { Sparkline } from "../components/charts";
import type { BrandContext } from "../components/Layout";
import { useOnNotification } from "../components/Notifications";
import { PlatformMark } from "../components/PlatformMark";
import { Button, ErrorNotice, Field, Loading, PageHeader } from "../components/ui";
import { formatCompact } from "../format";
import { useLoad } from "../useLoad";
import type { Channel, ChannelTrend, DataSources } from "../types";

export function MyAccountsPage() {
  const { brand } = useOutletContext<BrandContext>();
  const { platforms } = useCatalog();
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
  const withoutData = accounts.some((item) => item.platform !== "linkedin" && !canRefresh(item, sources));

  return (
    <>
      <PageHeader title="Moje konta" lead="Profile tej marki. Na nie publikujesz i z nich wracają wyniki." />
      {withoutData && (
        <p className="notice notice-info">
          Statystyki włączysz w <Link to="/ustawienia">Integracjach</Link>: kluczem YouTube dla kanału, tokenem Apify
          dla Instagrama, TikToka i Facebooka.
        </p>
      )}
      <div className="account-grid">
        {accounts.map((item) => (
          <AccountTile key={item.id} brandId={brand.id} account={item} trend={trends[item.id]} onOpen={() => setOpened(item.id)} />
        ))}
        {missing.map((platform) => (
          <AddTile key={platform.key} brandId={brand.id} platform={platform.key} name={platform.name} onAdded={reload} />
        ))}
      </div>
      {account && (
        <AccountDrawer brandId={brand.id} channel={account} trend={trends[account.id]} canSync={canRefresh(account, sources)}
          onRefreshed={reload} onClose={() => setOpened(null)} onRemoved={() => { setOpened(null); reload(); }} />
      )}
    </>
  );
}

function AccountTile({ brandId, account, trend, onOpen }: { brandId: string; account: Channel; trend?: ChannelTrend; onOpen: () => void }) {
  return (
    <button type="button" className="tile account-tile" onClick={onOpen} aria-label={`${account.title}: szczegóły konta`}>
      <AccountAvatar brandId={brandId} kind="channel" account={account} name={account.title} />
      <span className="row-main">
        <strong className="clamp-1">{account.title || account.external_id}</strong>
        <span className={`small ${account.error ? "status-error" : "muted"} clamp-1`}>{account.error || account.handle || account.external_id}</span>
      </span>
      {account.synced_at ? (
        <>
          <span className="account-number"><strong>{formatCompact(account.subscribers)}</strong> <Growth value={trend?.growth ?? null} /></span>
          <Sparkline values={trend?.history ?? []} width={100} height={30} label={historyLabel(trend?.history ?? [0])} />
        </>
      ) : <span className="muted small account-number">Bez danych</span>}
    </button>
  );
}

function AddTile({ brandId, platform, name, onAdded }: { brandId: string; platform: string; name: string; onAdded: () => Promise<void> }) {
  const [open, setOpen] = useState(false);
  const [address, setAddress] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function add(event: FormEvent) {
    event.preventDefault();
    if (address.trim().length < 2) return setError("Wklej link do konta.");
    setBusy(true);
    setError("");
    try {
      await api.addChannel(brandId, address, "own", platform);
      await onAdded();
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  if (!open) {
    return (
      <button type="button" className="tile tile-empty account-tile" onClick={() => setOpen(true)}>
        <PlatformMark platform={platform} />
        <span className="row-main"><strong>{name}</strong><span className="muted small">+ Dodaj konto</span></span>
      </button>
    );
  }
  return (
    <form className="tile tile-empty" onSubmit={add} noValidate>
      <Field label={`Link do konta: ${name}`} value={address} onChange={setAddress} maxLength={300} autoFocus />
      {error && <p className="status-error">{error}</p>}
      <div className="row">
        <Button type="submit" disabled={busy}>{busy ? "Dodaję…" : "Dodaj"}</Button>
        <Button type="button" variant="quiet" onClick={() => setOpen(false)}>Anuluj</Button>
      </div>
    </form>
  );
}

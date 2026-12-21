import { useState, type FormEvent } from "react";
import { Link, useOutletContext } from "react-router-dom";
import { api } from "../api";
import { useCatalog } from "../catalog";
import type { BrandContext } from "../components/Layout";
import { Badge, Button, ErrorNotice, Field, Loading, PageHeader } from "../components/ui";
import { APIFY_COST_HINT, canRefresh, ChannelCard } from "../components/WatchedAccounts";
import { useOnNotification } from "../components/Notifications";
import { useLoad } from "../useLoad";
import type { Channel, DataSources } from "../types";

export function MyAccountsPage() {
  const { brand } = useOutletContext<BrandContext>();
  const { platforms } = useCatalog();
  const { data, setData, error } = useLoad(
    () => Promise.all([api.channels(brand.id, "own"), api.integrations()]),
    [brand.id],
  );
  useOnNotification("refresh", brand.id, () =>
    api.channels(brand.id, "own").then((next) => setData((current) => current && [next, current[1]])));
  const [showOthers, setShowOthers] = useState(false);

  if (error) return <ErrorNotice message={error} />;
  if (!data) return <Loading />;
  const [accounts, integrations] = data;
  const connected = (provider: string) => integrations.find((item) => item.provider === provider)?.status === "connected";
  const sources: DataSources = { youtube: connected("youtube"), apify: connected("apify") };
  const setAccounts = (next: Channel[]) => setData([next, integrations]);

  const used = new Set([...brand.platforms, ...accounts.map((a) => a.platform)]);
  const main = platforms.filter((p) => used.has(p.key));
  const others = platforms.filter((p) => !used.has(p.key));

  const slot = (platform: { key: string; name: string }) => (
    <PlatformSlot key={platform.key} brandId={brand.id} platform={platform.key} name={platform.name}
      accounts={accounts.filter((a) => a.platform === platform.key)} sources={sources}
      onAdded={(account) => setAccounts([...accounts, account])}
      onChange={(account) => setAccounts(accounts.map((a) => (a.id === account.id ? account : a)))}
      onRemoved={(id) => setAccounts(accounts.filter((a) => a.id !== id))} />
  );

  return (
    <>
      <PageHeader title="Moje konta"
        lead="Konta tej marki w mediach społecznościowych. Są potrzebne do publikacji i do analizy wyników." />
      {main.map(slot)}
      {others.length > 0 && (showOthers ? others.map(slot) : (
        <Button variant="quiet" onClick={() => setShowOthers(true)}>
          Dodaj konto w innym serwisie ({others.map((p) => p.name).join(", ")})
        </Button>
      ))}
    </>
  );
}

type SlotProps = {
  brandId: string;
  platform: string;
  name: string;
  accounts: Channel[];
  sources: DataSources;
  onAdded: (account: Channel) => void;
  onChange: (account: Channel) => void;
  onRemoved: (id: number) => void;
};

function PlatformSlot({ brandId, platform, name, accounts, sources, onAdded, onChange, onRemoved }: SlotProps) {
  const [address, setAddress] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function add(event: FormEvent) {
    event.preventDefault();
    if (address.trim().length < 2) return setError("Wklej link do konta.");
    setBusy(true);
    setError("");
    try {
      onAdded(await api.addChannel(brandId, address, "own", platform));
      setAddress("");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card account-slot">
      <header className="account-slot-head">
        <h2>{name}</h2>
        {accounts.length > 0 ? <Badge tone="ok">Dodano</Badge> : <Badge>Brak konta</Badge>}
      </header>

      {accounts.map((account) => (
        <ChannelCard key={account.id} brandId={brandId} channel={account}
          canSync={canRefresh(account, sources)}
          onChange={onChange} onRemoved={() => onRemoved(account.id)} />
      ))}

      {accounts.length === 0 && (
        <form className="inline-form" onSubmit={add} noValidate>
          <Field label={`Link do konta na ${name}`} value={address} onChange={setAddress} maxLength={300}
            placeholder="Nie masz jeszcze konta? Zostaw puste i wróć tu później." />
          <Button type="submit" disabled={busy}>{busy ? "Dodaję…" : "Dodaj"}</Button>
        </form>
      )}
      {error && <ErrorNotice message={error} />}

      <div className="publish-status">
        <span className="field-label">Publikacja</span>
        <span className="muted">
          Połączenie konta do automatycznej publikacji pojawi się w wersji 0.9.2.
          {platform === "youtube" && !sources.youtube && (
            <> Statystyki kanału włączysz kluczem YouTube w <Link to="/ustawienia">Integracjach</Link>.</>
          )}
          {["instagram", "tiktok", "facebook"].includes(platform) && !sources.apify && (
            <> Statystyki konta włączysz tokenem Apify w <Link to="/ustawienia">Integracjach</Link>.</>
          )}
          {["instagram", "tiktok", "facebook"].includes(platform) && sources.apify && <> {APIFY_COST_HINT}</>}
        </span>
      </div>
    </section>
  );
}

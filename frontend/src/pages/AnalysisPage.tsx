import { useEffect } from "react";
import { Link, useOutletContext, useSearchParams } from "react-router-dom";
import { api } from "../api";
import { CompetitorSearch } from "../components/CompetitorSearch";
import { ReportsPanel } from "../components/ReportsPanel";
import type { BrandContext } from "../components/Layout";
import { ErrorNotice, Loading, PageHeader, Tabs } from "../components/ui";
import { RefreshSchedule } from "../components/RefreshSchedule";
import { WatchedAccounts } from "../components/WatchedAccounts";
import { useOnNotification } from "../components/Notifications";
import { useLoad } from "../useLoad";
import type { Channel } from "../types";

export function AnalysisPage() {
  const { brand, reload: reloadBrand } = useOutletContext<BrandContext>();
  const accounts = () => Promise.all([api.channels(brand.id, "competitor"), api.channelTrends(brand.id)]);
  const { data, setData, error } = useLoad(() => Promise.all([accounts(), api.integrations()]), [brand.id]);
  const refreshAccounts = () => accounts().then((next) => setData((current) => current && [next, current[1]]));

  useOnNotification("refresh", brand.id, refreshAccounts);

  const [params, setParams] = useSearchParams();
  const loaded = data !== null;

  useEffect(() => {
    if (loaded && !params.get("widok")) {
      setParams({ widok: data[0][0].length > 0 ? "obserwowane" : "szukaj" }, { replace: true });
    }
  }, [loaded]); // tylko raz: domyślna zakładka przy wejściu na stronę

  if (error) return <ErrorNotice message={error} />;
  if (!data) return <Loading />;
  const [[channels, trends], integrations] = data;
  const connected = (provider: string) => integrations.find((item) => item.provider === provider)?.status === "connected";
  const setChannels = (next: Channel[]) => setData([[next, trends], integrations]);
  const added = async (channel: Channel) => { setChannels([...channels, channel]); await reloadBrand(); };
  const view = params.get("widok") ?? "szukaj";

  return (
    <>
      <PageHeader kicker="02 · Analiza" title="Virtual Hunter" lead="Znajdź konkurencję, miej ją na oku i zamów raport."
        meta={<RefreshSchedule brandId={brand.id} />} />
      <Tabs label="Analiza" value={view} onChange={(key) => setParams({ widok: key })}
        tabs={[["obserwowane", "Obserwowane", channels.length], ["szukaj", "Szukaj konkurencji"], ["raporty", "Raporty"]]} />

      {view === "szukaj" && (!connected("anthropic") && !connected("youtube") ? (
        <p className="notice notice-warn">
          Żeby wyszukiwać konkurencję, podłącz Claude (cały internet) i YouTube (liczby kanałów)
          w <Link to="../ustawienia">Integracjach</Link>.
        </p>
      ) : (
        <CompetitorSearch brandId={brand.id} onObserved={added} />
      ))}
      {view === "obserwowane" && (
        <WatchedAccounts brandId={brand.id} channels={channels} trends={trends}
          sources={{ youtube: connected("youtube"), apify: connected("apify") }}
          onAdded={added}
          onRefreshed={refreshAccounts}
          onRemoved={async (ids) => { setChannels(channels.filter((c) => !ids.includes(c.id))); await reloadBrand(); }} />
      )}
      {view === "raporty" && <ReportsPanel brandId={brand.id} canWrite={connected("anthropic")} />}
    </>
  );
}

import { useEffect } from "react";
import { Link, useOutletContext, useSearchParams } from "react-router-dom";
import { api } from "../api";
import { CompetitorSearch } from "../components/CompetitorSearch";
import { ReportsPanel } from "../components/ReportsPanel";
import type { BrandContext } from "../components/Layout";
import { ErrorNotice, Loading, PageHeader } from "../components/ui";
import { RefreshSchedule } from "../components/RefreshSchedule";
import { WatchedAccounts } from "../components/WatchedAccounts";
import { useOnNotification } from "../components/Notifications";
import { useLoad } from "../useLoad";
import type { Channel } from "../types";

export function AnalysisPage() {
  const { brand, reload: reloadBrand } = useOutletContext<BrandContext>();
  const { data, setData, error } = useLoad(
    () => Promise.all([api.channels(brand.id, "competitor"), api.integrations()]),
    [brand.id],
  );

  useOnNotification("refresh", brand.id, () =>
    api.channels(brand.id, "competitor").then((next) => setData((current) => current && [next, current[1]])));

  const [params, setParams] = useSearchParams();
  const loaded = data !== null;

  useEffect(() => {
    if (loaded && !params.get("widok")) {
      setParams({ widok: data[0].length > 0 ? "obserwowane" : "szukaj" }, { replace: true });
    }
  }, [loaded]); // tylko raz: domyślna zakładka przy wejściu na stronę

  if (error) return <ErrorNotice message={error} />;
  if (!data) return <Loading />;
  const [channels, integrations] = data;
  const connected = (provider: string) => integrations.find((item) => item.provider === provider)?.status === "connected";
  const setChannels = (next: Channel[]) => setData([next, integrations]);
  const added = async (channel: Channel) => { setChannels([...channels, channel]); await reloadBrand(); };
  const view = params.get("widok") ?? "szukaj";
  const tabs: [string, string][] = [
    ["szukaj", "Szukaj konkurencji"],
    ["obserwowane", `Obserwowane (${channels.length})`],
    ["raporty", "Raporty"],
  ];

  return (
    <>
      <PageHeader kicker="02 · Analiza" title="Virtual Hunter"
        lead="Znajdź konkurencję w całym internecie, miej ją na oku i zamów raport z trendami i pomysłami." />
      <div className="tabs" role="tablist" aria-label="Analiza">
        {tabs.map(([key, label]) => (
          <button key={key} role="tab" aria-selected={view === key} className={`tab ${view === key ? "tab-active" : ""}`}
            onClick={() => setParams({ widok: key })}>
            {label}
          </button>
        ))}
      </div>

      {view === "szukaj" && (!connected("anthropic") && !connected("youtube") ? (
        <p className="notice notice-warn">
          Żeby wyszukiwać konkurencję, podłącz Claude (cały internet) i YouTube (liczby kanałów)
          w <Link to="/ustawienia">Integracjach</Link>.
        </p>
      ) : (
        <CompetitorSearch brandId={brand.id} onObserved={added} />
      ))}
      {view === "obserwowane" && <RefreshSchedule brandId={brand.id} />}
      {view === "obserwowane" && (
        <WatchedAccounts brandId={brand.id} channels={channels}
          sources={{ youtube: connected("youtube"), apify: connected("apify") }}
          onAdded={added}
          onChange={(channel) => setChannels(channels.map((c) => (c.id === channel.id ? channel : c)))}
          onReplace={(synced) => setChannels(synced)}
          onRemoved={async (id) => { setChannels(channels.filter((c) => c.id !== id)); await reloadBrand(); }} />
      )}
      {view === "raporty" && <ReportsPanel brandId={brand.id} canWrite={connected("anthropic")} />}
    </>
  );
}

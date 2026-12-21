import { useOutletContext, useSearchParams } from "react-router-dom";
import type { BrandContext } from "../components/Layout";
import { MediaLibrary } from "../components/MediaLibrary";
import { PageHeader } from "../components/ui";
import { PlannedCard } from "./PlannedStep";

const TABS: [string, string][] = [["materialy", "Materiały"], ["projekty", "Projekty"]];

export function ProductionPage() {
  const { brand } = useOutletContext<BrandContext>();
  const [params, setParams] = useSearchParams();
  const step = brand.progress.find((item) => item.key === "production")!;
  const view = params.get("widok") === "projekty" ? "projekty" : "materialy";

  return (
    <>
      <PageHeader title={step.name} lead={step.summary} />
      <div className="tabs" role="tablist" aria-label="Produkcja">
        {TABS.map(([key, label]) => (
          <button key={key} role="tab" aria-selected={view === key} className={`tab ${view === key ? "tab-active" : ""}`}
            onClick={() => setParams({ widok: key })}>
            {label}
          </button>
        ))}
      </div>
      {view === "materialy" ? <MediaLibrary brandId={brand.id} /> : <PlannedCard stepKey="production" plannedIn={step.planned_in} />}
    </>
  );
}

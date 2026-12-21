import { useOutletContext, useSearchParams } from "react-router-dom";
import type { BrandContext } from "../components/Layout";
import { MediaLibrary } from "../components/MediaLibrary";
import { ProjectsPanel } from "../components/ProjectsPanel";
import { PageHeader } from "../components/ui";

const TABS: [string, string][] = [["projekty", "Projekty"], ["materialy", "Materiały"]];

export function ProductionPage() {
  const { brand, reload } = useOutletContext<BrandContext>();
  const [params, setParams] = useSearchParams();
  const step = brand.progress.find((item) => item.key === "production")!;
  const view = params.get("widok") === "materialy" ? "materialy" : "projekty";

  return (
    <>
      <PageHeader kicker="04 · Produkcja" title={step.name} lead={step.summary} />
      <div className="tabs" role="tablist" aria-label="Produkcja">
        {TABS.map(([key, label]) => (
          <button key={key} role="tab" aria-selected={view === key} className={`tab ${view === key ? "tab-active" : ""}`}
            onClick={() => setParams({ widok: key })}>
            {label}
          </button>
        ))}
      </div>
      {view === "materialy" ? <MediaLibrary brandId={brand.id} /> : <ProjectsPanel brand={brand} onBrandChange={reload} />}
    </>
  );
}

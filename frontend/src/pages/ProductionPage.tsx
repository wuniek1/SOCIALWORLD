import { useOutletContext, useSearchParams } from "react-router-dom";
import type { BrandContext } from "../components/Layout";
import { MediaLibrary } from "../components/MediaLibrary";
import { ProjectsPanel } from "../components/ProjectsPanel";
import { PageHeader, Tabs } from "../components/ui";

const TABS = [["projekty", "Projekty"], ["materialy", "Materiały"]] as const;

export function ProductionPage() {
  const { brand, reload } = useOutletContext<BrandContext>();
  const [params, setParams] = useSearchParams();
  const step = brand.progress.find((item) => item.key === "production")!;
  const view = params.get("widok") === "materialy" ? "materialy" : "projekty";

  return (
    <>
      <PageHeader kicker="04 · Produkcja" title={step.name} lead={step.summary} />
      <Tabs label="Produkcja" tabs={TABS} value={view} onChange={(key) => setParams({ widok: key })} />
      {view === "materialy" ? <MediaLibrary brandId={brand.id} /> : <ProjectsPanel brand={brand} onBrandChange={reload} />}
    </>
  );
}

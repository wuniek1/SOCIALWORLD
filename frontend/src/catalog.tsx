import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { api } from "./api";
import type { Catalog, StepKey } from "./types";
import { ErrorNotice, Loading } from "./components/ui";

const CatalogContext = createContext<Catalog | null>(null);

export function CatalogProvider({ children }: { children: ReactNode }) {
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.catalog().then(setCatalog, (e: Error) => setError(e.message));
  }, []);

  if (error) return <main className="page"><ErrorNotice message={error} /></main>;
  if (!catalog) return <Loading />;
  return <CatalogContext.Provider value={catalog}>{children}</CatalogContext.Provider>;
}

export function useCatalog(): Catalog {
  const catalog = useContext(CatalogContext);
  if (!catalog) throw new Error("useCatalog poza CatalogProvider");
  return catalog;
}

export const nameOf = (options: { key: string; name: string }[], key: string) =>
  options.find((option) => option.key === key)?.name ?? key;

/** Adresy pięciu modułów fali w obrębie marki. */
export const STEP_PATHS: Record<StepKey, string> = {
  brand: "marka", analysis: "analiza", topics: "tematy", production: "produkcja", publishing: "publikacja",
};

import { NavLink, Outlet, useParams } from "react-router-dom";
import { api } from "../api";
import { useCatalog } from "../catalog";
import { useLoad } from "../useLoad";
import type { Brand } from "../types";
import { NotificationBell } from "./Notifications";
import { ErrorNotice, Loading } from "./ui";

const STEP_PATHS: Record<string, string> = {
  brand: "marka",
  analysis: "analiza",
  topics: "tematy",
  production: "produkcja",
  publishing: "publikacja",
};

function StepMark({ state, index }: { state: string; index: number }) {
  return <span className={`step-mark step-${state}`} aria-hidden>{state === "done" ? "✓" : index + 1}</span>;
}

function MainMenu() {
  return (
    <nav className="main-menu" aria-label="Menu główne">
      <NavLink to="/koszty" className="nav-link"><span className="nav-icon" aria-hidden>$</span>Koszty</NavLink>
      <NotificationBell className="nav-link" />
    </nav>
  );
}

export function BrandLayout() {
  const { brandId = "" } = useParams();
  const { version } = useCatalog();
  const { data: brand, error, reload } = useLoad(() => api.brand(brandId), [brandId]);

  if (error) return <main className="page"><ErrorNotice message={error} /></main>;
  if (!brand) return <Loading />;

  return (
    <div className="shell">
      <aside className="sidebar">
        <NavLink to="/" className="logo">AI Brand Studio</NavLink>
        <MainMenu />
        <NavLink to="/" className="brand-switch" title="Zmień markę">
          <span className="brand-dot" style={{ background: brand.colors.primary ?? "#0f6e64" }} />
          <span>{brand.name}</span>
          <small>Zmień</small>
        </NavLink>

        <nav aria-label="Kroki pracy">
          <p className="nav-title">Proces</p>
          <ol className="steps">
            {brand.progress.map((step, index) => (
              <li key={step.key}>
                <NavLink to={STEP_PATHS[step.key]} className="nav-link">
                  <StepMark state={step.state} index={index} />
                  <span>{step.name}</span>
                </NavLink>
              </li>
            ))}
          </ol>
          <p className="nav-title">Marka</p>
          <NavLink to="branding" className="nav-link"><span className="nav-icon" aria-hidden>◆</span>Branding</NavLink>
          <NavLink to="odbiorcy" className="nav-link"><span className="nav-icon" aria-hidden>◎</span>Odbiorcy</NavLink>
          <NavLink to="konta" className="nav-link"><span className="nav-icon" aria-hidden>@</span>Moje konta</NavLink>
          <NavLink to="zespol" className="nav-link"><span className="nav-icon" aria-hidden>◎</span>Zespół</NavLink>
          <NavLink to="pamiec" className="nav-link"><span className="nav-icon" aria-hidden>✦</span>Pamięć marki</NavLink>
          <p className="nav-title">Studio</p>
          <NavLink to="/ustawienia" className="nav-link"><span className="nav-icon" aria-hidden>⚙</span>Integracje</NavLink>
        </nav>
        <p className="version">Wersja {version}</p>
      </aside>
      <main className="page">
        <Outlet context={{ brand, reload } satisfies BrandContext} />
      </main>
    </div>
  );
}

export type BrandContext = { brand: Brand; reload: () => Promise<void> };

export function PlainLayout() {
  return (
    <div className="plain">
      <header className="topbar">
        <NavLink to="/" className="logo">AI Brand Studio</NavLink>
        <nav className="topbar-nav" aria-label="Menu główne">
          <NavLink to="/" end className="topbar-link">Marki</NavLink>
          <NavLink to="/koszty" className="topbar-link">Koszty</NavLink>
          <NavLink to="/ustawienia" className="topbar-link">Integracje</NavLink>
          <NotificationBell className="topbar-link" />
        </nav>
      </header>
      <main className="page page-narrow">
        <Outlet />
      </main>
    </div>
  );
}

import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useParams } from "react-router-dom";
import { api } from "../api";
import { STEP_PATHS, useCatalog } from "../catalog";
import { mondayOf, useLivePulse } from "../live";
import { useLoad } from "../useLoad";
import type { Brand, BrandOverview, StepKey, WaveState } from "../types";
import logo from "../assets/brand/logo.svg";
import logoOnSun from "../assets/brand/logo-grafit.svg";
import { BrandName } from "./BrandName";
import { Icon } from "./Icon";
import { NotificationBell } from "./Notifications";
import { Ster } from "./Ster";
import { ErrorNotice, Loading } from "./ui";

const MARK: Record<WaveState, string> = { done: "✓", todo: "", running: "", waiting: "!", error: "!" };
const SPOKEN: Record<WaveState, string> = {
  done: "gotowe", todo: "", running: "w toku", waiting: "czeka na Ciebie", error: "błąd",
};

function StepMark({ state, index }: { state: WaveState; index: number }) {
  return <span className={`step-mark step-${state}`} aria-hidden>{MARK[state] || String(index + 1).padStart(2, "0")}</span>;
}

/** Na jasnym tle logo kolorowe, na żółtym – grafitowe (księga marki). */
function Logo({ onSun = false }: { onSun?: boolean }) {
  return <NavLink to="/" className="logo"><img src={onSun ? logoOnSun : logo} alt="DËNËGA – Twoje marki" /></NavLink>;
}

/** Marka otwarta ostatnio w tej przeglądarce: do niej wracają ekrany poza marką. */
const LAST_BRAND = "denega.last-brand";

function BrandReturn() {
  const { data: brands } = useLoad(() => api.brands(), []);
  const brand = brands?.find(({ id }) => id === localStorage.getItem(LAST_BRAND)) ?? brands?.[0];
  if (!brand) return null;
  return (
    <Link to={`/marka/${brand.id}`} className="button button-secondary brand-return" title={`Wróć do marki ${brand.name}`}>
      <Icon name="left" size={16} />
      <BrandName id={brand.id} name={brand.name} color={brand.colors.primary} logo={brand.logo} />
    </Link>
  );
}

export type BrandContext = {
  brand: Brand;
  reload: () => Promise<void>;
  overview: BrandOverview | null;
  refreshOverview: () => Promise<void>;
  pulse: number;
};

export function BrandLayout() {
  const { brandId = "" } = useParams();
  const { version } = useCatalog();
  const { data: brand, error, reload } = useLoad(() => api.brand(brandId), [brandId]);
  const { data: overview, reload: reloadOverview } = useLoad(() => api.overview(brandId, mondayOf(new Date())), [brandId]);
  const pulse = useLivePulse(brandId, Boolean(overview?.running.length));
  const [menuOpen, setMenuOpen] = useState(false);
  const { pathname } = useLocation();
  useEffect(() => setMenuOpen(false), [pathname]);
  useEffect(() => { if (brand) localStorage.setItem(LAST_BRAND, brand.id); }, [brand?.id]);

  useEffect(() => {
    if (pulse === 0) return;
    reload();
    reloadOverview();
  }, [pulse]);

  if (error) return <main className="page"><ErrorNotice message={error} /><Link to="/">Twoje marki</Link></main>;
  if (!brand) return <Loading />;
  const states = new Map(overview?.wave.map((step) => [step.key, step.state]));

  return (
    <div className="shell">
      <aside className={`sidebar ${menuOpen ? "sidebar-open" : ""}`}>
        <div className="sidebar-top">
          <Logo />
          <button type="button" className="menu-toggle" aria-expanded={menuOpen} aria-controls="brand-menu"
            onClick={() => setMenuOpen(!menuOpen)}>
            <Icon name={menuOpen ? "close" : "menu"} /><span>Menu</span>
          </button>
        </div>
        <NavLink to="/" className="brand-switch" title={`${brand.name}: zmień markę`} aria-label={`${brand.name}: zmień markę`}>
          <BrandName id={brand.id} name={brand.name} color={brand.colors.primary} logo={brand.logo} />
          <Icon name="swap" size={16} />
        </NavLink>

        <nav id="brand-menu" className="sidebar-nav" aria-label="Moduły marki">
          <NavLink to="przyplyw" className="nav-link"><Icon name="flow" />Przypływ</NavLink>
          <p className="nav-title">Fala</p>
          <ol className="steps">
            {brand.progress.map((step, index) => {
              const state = states.get(step.key as StepKey) ?? step.state;
              return (
                <li key={step.key}>
                  <NavLink to={STEP_PATHS[step.key as StepKey]} className="nav-link">
                    <StepMark state={state} index={index} />
                    <span>{step.name}</span>
                    {SPOKEN[state] && <span className="visually-hidden">, {SPOKEN[state]}</span>}
                  </NavLink>
                </li>
              );
            })}
          </ol>
          <p className="nav-title">Port</p>
          <NavLink to="odbiorcy" className="nav-link"><Icon name="harbor" />Harbor · Odbiorcy</NavLink>
          <NavLink to="branding" className="nav-link"><Icon name="branding" />Branding</NavLink>
          <NavLink to="konta" className="nav-link"><Icon name="accounts" />Moje konta</NavLink>
          <NavLink to="zespol" className="nav-link"><Icon name="crew" />Załoga</NavLink>
          <NavLink to="pamiec" className="nav-link"><Icon name="memory" />Pamięć marki</NavLink>
          <p className="nav-title">Studio</p>
          <NavLink to="koszty" className="nav-link"><Icon name="costs" />Koszty</NavLink>
          <NavLink to="ustawienia" className="nav-link"><Icon name="settings" />Integracje</NavLink>
          <p className="version">DËNËGA {version}</p>
        </nav>
      </aside>
      <div className="workspace">
        <div className="workbar">
          <Ster brand={brand} overview={overview} />
          <NotificationBell />
        </div>
        <main className="page">
          <Outlet context={{ brand, reload, overview, refreshOverview: reloadOverview, pulse } satisfies BrandContext} />
        </main>
      </div>
    </div>
  );
}

export function PlainLayout({ wide = false }: { wide?: boolean }) {
  return (
    <div className="plain">
      <header className="topbar">
        <Logo onSun />
        <nav className="topbar-nav" aria-label="Menu główne">
          {!wide && <BrandReturn />}
          <NavLink to="/" end className="topbar-link">Marki</NavLink>
          <NavLink to="/koszty" className="topbar-link">Koszty</NavLink>
          <NavLink to="/ustawienia" className="topbar-link">Integracje</NavLink>
          <Ster />
          <NotificationBell />
        </nav>
      </header>
      <main className={wide ? "page-wide" : "page page-narrow"}>
        <Outlet />
      </main>
    </div>
  );
}

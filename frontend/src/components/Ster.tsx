import { useEffect, useMemo, useRef, useState, type KeyboardEvent as ReactKeyboardEvent } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import { STEP_PATHS, nameOf, useCatalog } from "../catalog";
import type { Brand, BrandOverview, StepKey, SterPlan } from "../types";
import { Button, ErrorNotice } from "./ui";

type Command = { group: string; label: string; hint?: string; to: string; plan?: boolean };

const COMMAND_MIN = 8;

function commandsFor(brand?: Brand, overview?: BrandOverview | null): Command[] {
  const list: Command[] = [];
  if (brand && overview) {
    const names = new Map(overview.wave.map((step) => [step.key, step.name]));
    overview.waiting.forEach((e) => list.push({ group: "Czeka na Ciebie", label: e.title, hint: names.get(e.module), to: e.link }));
    overview.errors.forEach((e) => list.push({ group: "Do naprawy", label: e.title, hint: e.detail, to: e.link }));
    overview.running.forEach((e) => list.push({ group: "W toku", label: e.title, hint: e.detail, to: e.link }));
  }
  if (brand) {
    const base = `/marka/${brand.id}`;
    list.push({ group: brand.name, label: "Przypływ", hint: "Fala tygodnia i kalendarz", to: `${base}/przyplyw` });
    brand.progress.forEach((step) =>
      list.push({ group: brand.name, label: step.name, hint: step.summary, to: `${base}/${STEP_PATHS[step.key as StepKey]}` }));
    list.push(
      { group: brand.name, label: "Harbor · Odbiorcy", hint: "Segmenty, targetowanie, partnerzy", to: `${base}/odbiorcy` },
      { group: brand.name, label: "Branding", hint: "Logo, kolory, fonty, styl", to: `${base}/branding` },
      { group: brand.name, label: "Moje konta", to: `${base}/konta` },
      { group: brand.name, label: "Załoga", hint: "Agenci marki", to: `${base}/zespol` },
      { group: brand.name, label: "Pamięć marki", to: `${base}/pamiec` },
    );
  }
  list.push(
    { group: "Studio", label: "Twoje marki", to: "/" },
    { group: "Studio", label: "Nowa marka", to: "/nowa-marka" },
    { group: "Studio", label: "Przenieś markę", to: "/przenies" },
    { group: "Studio", label: "Koszty", to: "/koszty" },
    { group: "Studio", label: "Integracje i klucze", to: "/ustawienia" },
  );
  return list;
}

const normalize = (text: string) => text.toLocaleLowerCase("pl").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/ł/g, "l");

function PlanView({ brand, plan, onBack, onDone }: {
  brand: Brand; plan: SterPlan; onBack: () => void; onDone: (link: string) => void;
}) {
  const catalog = useCatalog();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const when = plan.publish_at && new Date(plan.publish_at).toLocaleString("pl-PL", {
    weekday: "long", day: "numeric", month: "long", hour: "2-digit", minute: "2-digit",
  });

  async function approve() {
    setBusy(true);
    setError("");
    try {
      const item = await api.createProject(brand.id, {
        title: plan.title, brief: plan.brief, format: plan.format, platform: plan.platform, segment_id: plan.segment_id,
      });
      onDone(`/marka/${brand.id}/produkcja?widok=projekty&projekt=${item.id}`);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  return (
    <div className="ster-plan">
      <p className="kicker">Plan Załogi · „{plan.command}”</p>
      <h2>{plan.title}</h2>
      <ul className="ster-facts">
        <li>{nameOf(catalog.formats, plan.format)}</li>
        <li>{nameOf(catalog.platforms, plan.platform)}</li>
        {plan.segment && <li>Dla: {plan.segment}</li>}
        <li>{when ? `Publikacja: ${when}` : "Termin wybierzesz w High Tide"}</li>
      </ul>
      <p className="pre">{plan.brief}</p>
      <ol className="ster-steps">
        {plan.steps.map((step) => <li key={step.agent + step.task}><strong>{step.agent}</strong> {step.task}</li>)}
      </ol>
      <p className="muted">Zatwierdzenie zleca szkic w Wave Studio (kilka centów za szkic i kontrole). Grafiki i wideo
        wycenisz przed zleceniem, a publikację zaplanujesz po akceptacji szkicu.</p>
      {error && <ErrorNotice message={error} />}
      <div className="row">
        <Button onClick={approve} disabled={busy}>{busy ? "Zlecam…" : "Zatwierdź i zleć"}</Button>
        <Button variant="quiet" onClick={onBack} disabled={busy}>Wróć</Button>
      </div>
    </div>
  );
}

/** Ster: paleta pod Ctrl K – przejście do modułu, zadania w toku albo decyzji, która czeka,
 * a w marce także polecenie dla Załogi w zwykłych słowach, z planem do zatwierdzenia. */
export function Ster({ brand, overview }: { brand?: Brand; overview?: BrandOverview | null }) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const [plan, setPlan] = useState<SterPlan | null>(null);
  const [planning, setPlanning] = useState(false);
  const [error, setError] = useState("");
  const navigate = useNavigate();
  const opener = useRef<HTMLButtonElement>(null);

  const all = useMemo(() => commandsFor(brand, overview), [brand, overview]);
  const found = useMemo(() => {
    const words = normalize(query).split(/\s+/).filter(Boolean);
    const matches = all.filter((c) => words.every((w) => normalize(`${c.label} ${c.hint ?? ""} ${c.group}`).includes(w)));
    const command = query.trim();
    if (!brand || command.length < COMMAND_MIN || !command.includes(" ")) return matches;
    return [...matches, { group: "Polecenie", label: `Ułóż plan dla Załogi: „${command}”`,
      hint: "Producent zamieni to na projekt do zatwierdzenia", to: "", plan: true }];
  }, [all, query, brand]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setOpen((value) => !value);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const wasOpen = useRef(false);
  useEffect(() => {
    setQuery("");
    setActive(0);
    setPlan(null);
    setError("");
    if (wasOpen.current && !open) opener.current?.focus({ preventScroll: true });
    wasOpen.current = open;
  }, [open]);

  useEffect(() => setActive(0), [query]);

  function go(command: Command | undefined) {
    if (!command) return;
    if (command.plan && brand) {
      setPlanning(true);
      setError("");
      api.sterPlan(brand.id, query.trim()).then(setPlan, (e: Error) => setError(e.message)).finally(() => setPlanning(false));
      return;
    }
    setOpen(false);
    navigate(command.to);
  }

  function onKeyDown(event: ReactKeyboardEvent) {
    if (event.key === "Escape") setOpen(false);
    else if (plan || planning) return;
    else if (event.key === "ArrowDown") { event.preventDefault(); setActive((i) => Math.min(i + 1, found.length - 1)); }
    else if (event.key === "ArrowUp") { event.preventDefault(); setActive((i) => Math.max(i - 1, 0)); }
    else if (event.key === "Enter") { event.preventDefault(); go(found[active]); }
  }

  return (
    <>
      <button ref={opener} type="button" className="ster-open" onClick={() => setOpen(true)} aria-haspopup="dialog">
        <span>{brand ? "Ster: przejdź albo wydaj polecenie" : "Ster: przejdź do…"}</span><kbd>Ctrl K</kbd>
      </button>
      {open && <div className="drawer-backdrop" onClick={() => setOpen(false)} aria-hidden />}
      {open && (
        <div className="ster" role="dialog" aria-modal="true" aria-label="Ster" onKeyDown={onKeyDown}>
          {plan && brand ? (
            <PlanView brand={brand} plan={plan} onBack={() => setPlan(null)}
              onDone={(link) => { setOpen(false); navigate(link); }} />
          ) : (
            <>
              <input
                autoFocus
                role="combobox"
                aria-expanded="true"
                aria-controls="ster-list"
                aria-activedescendant={found[active] ? `ster-${active}` : undefined}
                aria-label="Dokąd płyniemy?"
                placeholder={brand ? "Dokąd płyniemy? Albo polecenie: „zrób rolkę o… na piątek”" : "Dokąd płyniemy? Moduł, marka, ustawienia…"}
                value={query}
                disabled={planning}
                onChange={(event) => setQuery(event.target.value)}
              />
              <ul id="ster-list" className="ster-list" role="listbox" aria-label="Wyniki">
                {found.map((command, index) => (
                  <li
                    key={`${command.group}-${command.label}-${command.to}`}
                    id={`ster-${index}`}
                    role="option"
                    aria-selected={index === active}
                    className={`${index === active ? "ster-active" : ""} ${command.plan ? "ster-command" : ""}`}
                    onMouseEnter={() => setActive(index)}
                    onClick={() => go(command)}
                  >
                    <span className="ster-group">{command.group}</span>
                    <strong>{command.label}</strong>
                    {command.hint && <span className="ster-hint">{command.hint}</span>}
                  </li>
                ))}
                {found.length === 0 && <li className="ster-empty">Nic nie pasuje. Spróbuj innego słowa.</li>}
              </ul>
              {planning && <p className="ster-wait" aria-live="polite">Producent układa plan…</p>}
              {error && <div className="ster-wait"><ErrorNotice message={error} /></div>}
            </>
          )}
          {!plan && <p className="ster-help"><kbd>↑</kbd> <kbd>↓</kbd> wybór · <kbd>Enter</kbd> przejdź · <kbd>Esc</kbd> zamknij</p>}
        </div>
      )}
    </>
  );
}

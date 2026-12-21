import { useEffect, useMemo, useRef, useState, type KeyboardEvent as ReactKeyboardEvent } from "react";
import { useNavigate } from "react-router-dom";
import { STEP_PATHS } from "../catalog";
import type { Brand, BrandOverview, StepKey } from "../types";

type Command = { group: string; label: string; hint?: string; to: string };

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

/** Ster: paleta pod Ctrl K – przejście do modułu, zadania w toku albo decyzji, która czeka. */
export function Ster({ brand, overview }: { brand?: Brand; overview?: BrandOverview | null }) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const navigate = useNavigate();
  const opener = useRef<HTMLButtonElement>(null);

  const all = useMemo(() => commandsFor(brand, overview), [brand, overview]);
  const found = useMemo(() => {
    const words = normalize(query).split(/\s+/).filter(Boolean);
    return all.filter((c) => words.every((w) => normalize(`${c.label} ${c.hint ?? ""} ${c.group}`).includes(w)));
  }, [all, query]);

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
    if (wasOpen.current && !open) opener.current?.focus({ preventScroll: true });
    wasOpen.current = open;
  }, [open]);

  useEffect(() => setActive(0), [query]);

  function go(command: Command | undefined) {
    if (!command) return;
    setOpen(false);
    navigate(command.to);
  }

  function onKeyDown(event: ReactKeyboardEvent) {
    if (event.key === "Escape") setOpen(false);
    else if (event.key === "ArrowDown") { event.preventDefault(); setActive((i) => Math.min(i + 1, found.length - 1)); }
    else if (event.key === "ArrowUp") { event.preventDefault(); setActive((i) => Math.max(i - 1, 0)); }
    else if (event.key === "Enter") { event.preventDefault(); go(found[active]); }
  }

  return (
    <>
      <button ref={opener} type="button" className="ster-open" onClick={() => setOpen(true)} aria-haspopup="dialog">
        <span>Ster: przejdź do…</span><kbd>Ctrl K</kbd>
      </button>
      {open && <div className="drawer-backdrop" onClick={() => setOpen(false)} aria-hidden />}
      {open && (
        <div className="ster" role="dialog" aria-modal="true" aria-label="Ster" onKeyDown={onKeyDown}>
          <input
            autoFocus
            role="combobox"
            aria-expanded="true"
            aria-controls="ster-list"
            aria-activedescendant={found[active] ? `ster-${active}` : undefined}
            aria-label="Dokąd płyniemy?"
            placeholder="Dokąd płyniemy? Moduł, zadanie, decyzja…"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
          <ul id="ster-list" role="listbox" aria-label="Wyniki">
            {found.map((command, index) => (
              <li
                key={`${command.group}-${command.label}-${command.to}`}
                id={`ster-${index}`}
                role="option"
                aria-selected={index === active}
                className={index === active ? "ster-active" : ""}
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
          <p className="ster-help"><kbd>↑</kbd> <kbd>↓</kbd> wybór · <kbd>Enter</kbd> przejdź · <kbd>Esc</kbd> zamknij</p>
        </div>
      )}
    </>
  );
}

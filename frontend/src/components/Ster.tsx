import { useEffect, useMemo, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api";
import { STEP_PATHS, nameOf, useCatalog } from "../catalog";
import type { Brand, BrandOverview, StepKey, SterPlan } from "../types";
import { BrandName } from "./BrandName";
import { Icon } from "./Icon";
import { Button, ErrorNotice, IconButton } from "./ui";

type Command = { group: string; label: string; hint?: string; to: string; plan?: boolean };

const COMMAND_MIN = 8;
const EXAMPLE = "Zrób rolkę o pierwszym rowerze córki na piątek";
const REPORT_COMMAND = "Zrób karuzelę z ostatniego raportu";
const CAPTIONS: Record<StepKey, string> = {
  brand: "DNA i styl", analysis: "Konta i trendy", topics: "Tematy", production: "Produkcja", publishing: "Publikacja",
};

function commandsFor(brand?: Brand, overview?: BrandOverview | null): Command[] {
  const list: Command[] = [];
  const base = brand ? `/marka/${brand.id}` : "";
  if (brand && overview) {
    const names = new Map(overview.wave.map((step) => [step.key, step.name]));
    overview.waiting.forEach((e) => list.push({ group: "Czeka na Ciebie", label: e.title, hint: names.get(e.module), to: e.link }));
    overview.errors.forEach((e) => list.push({ group: "Do naprawy", label: e.title, hint: e.detail, to: e.link }));
    overview.running.forEach((e) => list.push({ group: "W toku", label: e.title, hint: e.detail, to: e.link }));
  }
  if (brand) {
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
    { group: "Studio", label: "Przenieś markę", to: `${base}/przenies` },
    { group: "Studio", label: "Koszty", to: `${base}/koszty` },
    { group: "Studio", label: "Integracje i klucze", to: `${base}/ustawienia` },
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

/** „grudnia”: nazwa bieżącego miesiąca w dopełniaczu. */
const monthOf = (date: Date) => date.toLocaleDateString("pl-PL", { day: "numeric", month: "long" }).split(" ")[1];

function countLabel(count: number, module: StepKey): string {
  const [last, tens] = [count % 10, count % 100];
  const few = last >= 2 && last <= 4 && (tens < 12 || tens > 14);
  if (module === "topics") return `${count} ${count === 1 ? "nowy" : few ? "nowe" : "nowych"}`;
  return `${count} ${few ? "czekają" : "czeka"}`;
}

/** Pięć modułów fali; żółty jest ten, w którym coś czeka na Ciebie. */
function ModuleCards({ brand, overview, onGo }: { brand: Brand; overview?: BrandOverview | null; onGo: () => void }) {
  return (
    <ol className="ster-modules">
      {brand.progress.map((step, index) => {
        const key = step.key as StepKey;
        const waiting = overview?.waiting.filter((entry) => entry.module === key) ?? [];
        const count = waiting.reduce((sum, entry) => sum + entry.count, 0);
        return (
          <li key={key}>
            <Link to={waiting[0]?.link ?? `/marka/${brand.id}/${STEP_PATHS[key]}`} onClick={onGo}
              className={`ster-module${count ? " ster-module-waiting" : ""}`}>
              <span className="ster-number">{String(index + 1).padStart(2, "0")}{count > 0 && ` · ${countLabel(count, key)}`}</span>
              <strong>{step.name}</strong>
              <span>{CAPTIONS[key]}</span>
            </Link>
          </li>
        );
      })}
    </ol>
  );
}

function SterDialog({ brand, overview, onClose }: { brand?: Brand; overview?: BrandOverview | null; onClose: () => void }) {
  const [query, setQuery] = useState("");
  const [browsing, setBrowsing] = useState(false);
  const [active, setActive] = useState(0);
  const [plan, setPlan] = useState<SterPlan | null>(null);
  const [planning, setPlanning] = useState(false);
  const [error, setError] = useState("");
  const navigate = useNavigate();
  const dialog = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const close = () => dialog.current?.close();

  useEffect(() => { dialog.current?.showModal(); }, []);

  // Nawiasy są potrzebne: nowy Chrome zwraca ze scrollIntoView obietnicę, a React wziąłby ją za funkcję sprzątającą i zgasił ekran.
  useEffect(() => { document.getElementById(`ster-${active}`)?.scrollIntoView({ block: "nearest" }); }, [active]);

  const all = useMemo(() => commandsFor(brand, overview), [brand, overview]);
  const command = query.trim();
  const plannable = Boolean(brand) && command.length >= COMMAND_MIN && command.includes(" ");
  const found = useMemo(() => {
    const words = normalize(command).split(/\s+/).filter(Boolean);
    const matches = all.filter((c) => words.every((w) => normalize(`${c.label} ${c.hint ?? ""} ${c.group}`).includes(w)));
    if (!plannable) return matches;
    return [...matches, { group: "Polecenie", label: `Ułóż plan dla Załogi: „${command}”`,
      hint: "Producent zamieni to na projekt do zatwierdzenia", to: "", plan: true }];
  }, [all, command, plannable]);
  const listed = Boolean(command) || browsing;

  function change(text: string) {
    setQuery(text);
    setActive(0);
    setBrowsing(false);
    setError("");
  }

  function goTo(link: string) {
    close();
    navigate(link);
  }

  function askForPlan() {
    if (!brand) return;
    if (!plannable) {
      setError(`Napisz kilka słów, np. „${EXAMPLE}”.`);
      input.current?.focus();
      return;
    }
    setPlanning(true);
    setError("");
    api.sterPlan(brand.id, command).then(setPlan, (e: Error) => setError(e.message)).finally(() => setPlanning(false));
  }

  function choose(chosen: Command | undefined) {
    if (chosen?.plan) askForPlan();
    else if (chosen) goTo(chosen.to);
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (brand) askForPlan();
    else choose(found[active]);
  }

  function onKeyDown(event: KeyboardEvent) {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      if (listed) setActive(Math.min(active + 1, found.length - 1));
      else setBrowsing(true);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive(Math.max(active - 1, 0));
    } else if (event.key === "Enter" && listed) {
      event.preventDefault();
      choose(found[active]);
    }
  }

  const base = brand && `/marka/${brand.id}`;
  const suggestions: [string, () => void][] = base ? [
    ["Znajdź tematy na ten tydzień", () => goTo(`${base}/tematy`)],
    ["Co robi konkurencja?", () => goTo(`${base}/analiza`)],
    ["Karuzela z ostatniego raportu", () => { change(REPORT_COMMAND); input.current?.focus(); }],
    [`Wyniki publikacji z ${monthOf(new Date())}`, () => goTo(`${base}/publikacja?widok=wyniki`)],
  ] : all.map((item) => [item.label, () => goTo(item.to)]);

  return (
    <dialog ref={dialog} className="ster" aria-label="Ster" onClose={onClose}>
      <div className="ster-stage">
        {plan && brand ? <PlanView brand={brand} plan={plan} onBack={() => setPlan(null)} onDone={goTo} /> : (
          <>
            {brand && <span className="ster-brand"><BrandName id={brand.id} name={brand.name} color={brand.colors.primary} logo={brand.logo} /></span>}
            <h2>{brand ? "Co dziś wyrzuci fala?" : "Dokąd płyniemy?"}</h2>
            <p className="ster-lead">{brand ? "Napisz, czego potrzebujesz. Załoga ułoży plan, a Ty go zatwierdzisz."
              : "Wpisz nazwę ekranu albo wybierz go poniżej."}</p>
            <form className="ster-bar" onSubmit={submit}>
              <input ref={input} autoFocus role="combobox" aria-expanded={listed} aria-controls="ster-list" autoComplete="off"
                aria-activedescendant={listed && found[active] ? `ster-${active}` : undefined}
                aria-label={brand ? "Polecenie dla Załogi albo nazwa ekranu" : "Nazwa ekranu"}
                placeholder={brand ? EXAMPLE : "Marka, koszty, integracje…"}
                value={query} disabled={planning} onChange={(event) => change(event.target.value)} onKeyDown={onKeyDown} />
              <button type="submit" className="button button-dark" disabled={planning}>
                {planning ? "Układam plan…" : brand ? "Ułóż plan →" : "Przejdź →"}
              </button>
            </form>
            {error && <ErrorNotice message={error} />}
            {planning && <p className="ster-lead" role="status">Producent układa plan. To potrwa kilka sekund.</p>}
            {listed && !planning && (
              <ul id="ster-list" className="ster-list" role="listbox" aria-label="Wyniki">
                {found.map((item, index) => (
                  <li key={`${item.group}-${item.label}-${item.to}`} id={`ster-${index}`} role="option"
                    aria-selected={index === active} onMouseEnter={() => setActive(index)} onClick={() => choose(item)}>
                    <span className="ster-group">{item.group}</span>
                    <strong className="clamp-1">{item.label}</strong>
                    {item.hint && <span className="ster-hint">{item.hint}</span>}
                  </li>
                ))}
                {found.length === 0 && <li className="ster-empty">Nic nie pasuje. Spróbuj innego słowa.</li>}
              </ul>
            )}
            {!listed && (
              <div className="ster-suggestions">
                {suggestions.map(([label, action]) => <button key={label} type="button" onClick={action}>{label}</button>)}
              </div>
            )}
            {!listed && brand && <ModuleCards brand={brand} overview={overview} onGo={close} />}
            <p className="ster-help">
              {listed ? <><kbd>↑</kbd> <kbd>↓</kbd> wybór · <kbd>Enter</kbd> przejdź</> : <><kbd>↓</kbd> wszystkie ekrany i zadania</>}
              {" · "}<kbd>Esc</kbd> zamknij
            </p>
          </>
        )}
      </div>
      <IconButton icon="close" label="Zamknij Ster" className="ster-close" onClick={close} />
    </dialog>
  );
}

/** Ster pod Ctrl K: polecenie dla Załogi w zwykłych słowach (z planem do zatwierdzenia), a przy tym
 * przejście do modułu, zadania w toku albo decyzji, która czeka. */
export function Ster({ brand, overview }: { brand?: Brand; overview?: BrandOverview | null }) {
  const [open, setOpen] = useState(false);

  useEffect(() => {
    const onKey = (event: globalThis.KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setOpen((value) => !value);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const prompt = brand ? "co dziś robimy?" : "przejdź do…";

  return (
    <>
      <button type="button" className="ster-open" title="Ster (Ctrl K)" aria-label={`Ster: ${prompt}`} aria-haspopup="dialog"
        onClick={() => setOpen(true)}>
        <Icon name="helm" /><span>{prompt}</span><kbd>Ctrl K</kbd>
      </button>
      {open && <SterDialog brand={brand} overview={overview} onClose={() => setOpen(false)} />}
    </>
  );
}

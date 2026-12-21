import { useState, type FormEvent } from "react";
import { api } from "../api";
import { Badge, Button, ErrorNotice, Loading, PageHeader } from "../components/ui";
import { decimalText, formatNumber, formatUsd } from "../format";
import { useLoad } from "../useLoad";
import type { BudgetState, CostLine, CostSummary, PriceList, PriceRow } from "../types";

const YOUTUBE_DAILY_UNITS = 10_000;
const STATE: Record<BudgetState, { label: string; tone: "neutral" | "ok" | "warn" | "error" }> = {
  no_limit: { label: "Bez limitu", tone: "neutral" },
  ok: { label: "W budżecie", tone: "ok" },
  warning: { label: "Ponad 80% budżetu", tone: "warn" },
  exceeded: { label: "Budżet wyczerpany", tone: "error" },
};

const thisMonth = () => {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
};
const monthName = (month: string) =>
  new Intl.DateTimeFormat("pl-PL", { month: "long", year: "numeric" }).format(new Date(`${month}-01T12:00:00`));
const shiftMonth = (month: string, by: number) => {
  const date = new Date(`${month}-01T12:00:00`);
  date.setMonth(date.getMonth() + by);
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}`;
};

export function CostsPage() {
  const [month, setMonth] = useState(thisMonth);
  const { data, setData, error } = useLoad(() => api.costs(month), [month]);

  return (
    <>
      <PageHeader title="Koszty"
        lead="Ile kosztuje praca agentów i pobieranie danych. Ustaw miesięczny budżet marki: po jego wyczerpaniu Studio nie uruchomi kosztownych akcji." />
      <div className="month-switch">
        <Button variant="secondary" onClick={() => setMonth(shiftMonth(month, -1))} aria-label="Poprzedni miesiąc">‹</Button>
        <strong>{monthName(month)}</strong>
        <Button variant="secondary" disabled={month >= thisMonth()} onClick={() => setMonth(shiftMonth(month, 1))}
          aria-label="Następny miesiąc">›</Button>
      </div>
      {error && <ErrorNotice message={error} />}
      {!data && !error && <Loading />}
      {data && <Summary summary={data} editable={month === thisMonth()} onChange={setData} />}
      <PriceTable onSaved={() => api.costs(month).then(setData)} />
    </>
  );
}

type SummaryProps = { summary: CostSummary; editable: boolean; onChange: (summary: CostSummary) => void };

function Summary({ summary, editable, onChange }: SummaryProps) {
  const units = summary.youtube_units_today;
  return (
    <>
      <section className="card cost-total">
        <p className="muted">Razem w tym miesiącu</p>
        <p className="cost-big">{formatUsd(summary.total)}</p>
        {editable && (
          <p className="muted">
            YouTube dziś: {formatNumber(units)} z {formatNumber(YOUTUBE_DAILY_UNITS)} bezpłatnych jednostek
            {units >= YOUTUBE_DAILY_UNITS * 0.8 && " – limit odnowi się jutro"}.
          </p>
        )}
      </section>

      <h2 className="section-title">Marki i budżety</h2>
      {summary.brands.length === 0 && <p className="muted">Nie masz jeszcze żadnej marki.</p>}
      {summary.brands.map((brand) => (
        <BrandBudget key={brand.id} brand={brand} editable={editable}
          onSaved={(budget) => onChange({
            ...summary,
            brands: summary.brands.map((b) => (b.id === brand.id ? { ...b, budget, state: stateOf(b.spent, budget) } : b)),
          })} />
      ))}

      <div className="cost-split">
        <Breakdown title="Według usługi" lines={summary.providers} />
        <Breakdown title="Według zadania" lines={summary.purposes} />
      </div>
    </>
  );
}

/** Liczba wpisana z przecinkiem albo kropką; NaN, gdy to nie jest kwota (także puste pole i liczby ujemne). */
function parseAmount(text: string): number {
  const clean = text.trim().replace(",", ".");
  return /^\d+(\.\d+)?$/.test(clean) ? Number(clean) : NaN;
}

function stateOf(spent: number, budget: number | null): BudgetState {
  if (budget == null) return "no_limit";
  if (spent >= budget) return "exceeded";
  return spent >= budget * 0.8 ? "warning" : "ok";
}

type BrandRow = CostSummary["brands"][number];

function BrandBudget({ brand, editable, onSaved }: { brand: BrandRow; editable: boolean; onSaved: (budget: number | null) => void }) {
  const [value, setValue] = useState(decimalText(brand.budget));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const state = STATE[brand.state];
  const share = brand.budget ? Math.min(brand.spent / brand.budget, 1) : 0;

  async function save(event: FormEvent) {
    event.preventDefault();
    const amount = value.trim() === "" ? null : parseAmount(value);
    if (Number.isNaN(amount)) return setError("Wpisz kwotę w dolarach, np. 20.");
    setBusy(true);
    setError("");
    try {
      onSaved((await api.setBudget(brand.id, amount)).monthly_usd);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <article className="card budget">
      <header>
        <h3>{brand.name}</h3>
        <Badge tone={state.tone}>{state.label}</Badge>
      </header>
      <p>
        <strong>{formatUsd(brand.spent)}</strong>
        {brand.budget != null && <span className="muted"> z {formatUsd(brand.budget)}</span>}
      </p>
      {brand.budget != null && (
        <div className={`meter meter-${brand.state}`} role="meter" aria-valuemin={0} aria-valuemax={100}
          aria-valuenow={Math.round(share * 100)} aria-label={`Wykorzystanie budżetu marki ${brand.name}`}>
          <span style={{ width: `${share * 100}%` }} />
        </div>
      )}
      {editable && (
        <form className="row budget-form" onSubmit={save}>
          <label className="field">
            <span className="field-label">Budżet miesięczny (USD)</span>
            <input inputMode="decimal" value={value} onChange={(e) => setValue(e.target.value)} placeholder="bez limitu" />
          </label>
          <Button type="submit" variant="secondary" disabled={busy}>{busy ? "Zapisuję…" : "Zapisz"}</Button>
        </form>
      )}
      {error && <ErrorNotice message={error} />}
    </article>
  );
}

function Breakdown({ title, lines }: { title: string; lines: CostLine[] }) {
  return (
    <section>
      <h2 className="section-title">{title}</h2>
      {lines.length === 0 ? <p className="muted">Brak zużycia w tym miesiącu.</p> : (
        <table>
          <tbody>
            {lines.map((line) => (
              <tr key={line.key}><td>{line.name}</td><td className="num">{formatUsd(line.spent)}</td></tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

function PriceTable({ onSaved }: { onSaved: () => void }) {
  const { data, setData, error } = useLoad(() => api.prices(), []);
  const [open, setOpen] = useState(false);

  return (
    <section>
      <div className="section-head">
        <h2 className="section-title">Cennik</h2>
        <Button variant="quiet" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? "Zwiń cennik" : "Pokaż i zmień ceny"}
        </Button>
      </div>
      {error && <ErrorNotice message={error} />}
      {open && data && (
        <>
          <p className="muted">
            Ceny dostawców sprawdzone {data.checked_on}. Jeśli dostawca zmieni cennik, wpisz nową cenę – koszty
            przeliczą się od razu, także za poprzednie miesiące. YouTube jest bezpłatny w ramach dziennego limitu.
          </p>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Pozycja</th><th>Za</th><th className="num">Cena (USD)</th><th /></tr></thead>
              <tbody>
                {data.prices.map((price) => (
                  <PriceEditor key={price.key} price={price}
                    onSaved={(list) => { setData(list); onSaved(); }} />
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}

function PriceEditor({ price, onSaved }: { price: PriceRow; onSaved: (list: PriceList) => void }) {
  const [value, setValue] = useState(decimalText(price.usd));
  const [message, setMessage] = useState({ text: "", error: false });
  const [busy, setBusy] = useState(false);
  const amount = parseAmount(value);

  /** null przywraca cenę domyślną. */
  async function save(usd: number | null) {
    if (usd !== null && Number.isNaN(usd)) {
      return setMessage({ text: "Wpisz samą liczbę, np. 4,5.", error: true });
    }
    setBusy(true);
    try {
      const list = await api.setPrice(price.key, usd);
      setValue(decimalText(list.prices.find((p) => p.key === price.key)?.usd ?? null));
      setMessage({ text: "Zapisano", error: false });
      onSaved(list);
    } catch (e) {
      setMessage({ text: (e as Error).message, error: true });
    } finally {
      setBusy(false);
    }
  }

  return (
    <tr>
      <td>{price.label}</td>
      <td className="muted">{price.unit}</td>
      <td className="num">
        <input className="price-input" inputMode="decimal" value={value} aria-label={`Cena: ${price.label}`}
          onChange={(e) => { setValue(e.target.value); setMessage({ text: "", error: false }); }}
          onKeyDown={(e) => e.key === "Enter" && save(amount)} />
        {message.text && <p className={message.error ? "status-error" : "status-ok"} role="status">{message.text}</p>}
      </td>
      <td className="price-actions">
        <Button variant="secondary" disabled={busy || amount === price.usd} onClick={() => save(amount)}>Zapisz</Button>
        {price.changed && (
          <Button variant="quiet" disabled={busy} onClick={() => save(null)}>Przywróć {decimalText(price.default)}</Button>
        )}
      </td>
    </tr>
  );
}

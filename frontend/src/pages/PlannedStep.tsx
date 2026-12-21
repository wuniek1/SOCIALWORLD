import { Link, useOutletContext } from "react-router-dom";
import type { BrandContext } from "../components/Layout";
import { PageHeader } from "../components/ui";

const WHAT_COMES: Record<string, string[]> = {
  production: [
    "Wybór: rolka, karuzela, grafika, zdjęcie, film, miniatura",
    "Presety platform z formatem, rozdzielczością i kodekiem",
    "Scenariusz, storyboard i kontrola jakości przed eksportem",
    "Tematy oznaczone w kroku Tematy jako „Do produkcji” czekają tu na realizację",
    "Agenci korzystają z Twoich materiałów (zakładka Materiały) i brandingu marki",
  ],
  publishing: [
    "Kalendarz z kolejką gotowych materiałów",
    "Automatyczna publikacja po Twoim zatwierdzeniu",
    "Wyniki wracają do Analizy i pamięci marki",
  ],
};

export function PlannedStep({ stepKey }: { stepKey: string }) {
  const { brand } = useOutletContext<BrandContext>();
  const step = brand.progress.find((item) => item.key === stepKey)!;

  return (
    <>
      <PageHeader title={step.name} lead={step.summary} />
      <PlannedCard stepKey={stepKey} plannedIn={step.planned_in} />
    </>
  );
}

export function PlannedCard({ stepKey, plannedIn }: { stepKey: string; plannedIn: string | null }) {
  return (
    <div className="card planned">
      <p className="planned-tag">W budowie{plannedIn && ` · ${plannedIn}`}</p>
      <h2>Co tu będzie</h2>
      <ul className="checklist">
        {WHAT_COMES[stepKey].map((item) => <li key={item}>{item}</li>)}
      </ul>
      <p>
        Żeby ten krok ruszył od razu po aktualizacji, podłącz potrzebne konta w{" "}
        <Link to="/ustawienia">Integracjach</Link>.
      </p>
    </div>
  );
}

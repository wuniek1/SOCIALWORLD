import { Link, useOutletContext } from "react-router-dom";
import type { BrandContext } from "../components/Layout";
import { PageHeader } from "../components/ui";

const WHAT_COMES: Record<string, string[]> = {
  analysis: [
    "Statystyki Twoich kont pobierane automatycznie",
    "Porównanie z wybraną konkurencją",
    "Raport PDF: pozycja marki, luki tematyczne, formaty, które działają",
  ],
  topics: [
    "Codzienna lista 10 tematów z wynikiem 0–100",
    "Przykłady i uzasadnienie, dlaczego temat rośnie teraz",
    "Przycisk „Produkuj”, który przenosi temat do produkcji",
  ],
  production: [
    "Wybór: rolka, karuzela, grafika, zdjęcie, film, miniatura",
    "Presety platform z formatem, rozdzielczością i kodekiem",
    "Scenariusz, storyboard i kontrola jakości przed eksportem",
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
      <div className="card planned">
        <p className="planned-tag">W budowie · wersja {step.planned_in}</p>
        <h2>Co tu będzie</h2>
        <ul className="checklist">
          {WHAT_COMES[stepKey].map((item) => <li key={item}>{item}</li>)}
        </ul>
        <p>
          Żeby ten krok ruszył od razu po aktualizacji, podłącz potrzebne konta w{" "}
          <Link to="/ustawienia">Integracjach</Link>.
        </p>
      </div>
    </>
  );
}

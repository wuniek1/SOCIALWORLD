import { Link } from "react-router-dom";
import { api } from "../api";
import { useLoad } from "../useLoad";
import { ErrorNotice, Loading, PageHeader } from "../components/ui";

export function Home() {
  const { data: brands, error } = useLoad(() => api.brands(), []);

  if (error) return <ErrorNotice message={error} />;
  if (!brands) return <Loading />;

  if (brands.length === 0) {
    return (
      <section className="welcome">
        <h1>Zbudujmy Twoją markę</h1>
        <p className="lead">
          W kilku krokach opiszesz markę, a Studio dobierze zespół, który ją poprowadzi: od analizy, przez tematy,
          po gotowe materiały.
        </p>
        <div className="row">
          <Link to="/nowa-marka" className="button button-primary button-large">Utwórz pierwszą markę</Link>
          <Link to="/przenies" className="button button-secondary button-large">Przenieś istniejącą markę</Link>
        </div>
      </section>
    );
  }

  return (
    <>
      <PageHeader title="Twoje marki" action={
        <div className="row">
          <Link to="/przenies" className="button button-secondary">Przenieś markę</Link>
          <Link to="/nowa-marka" className="button button-primary">Dodaj markę</Link>
        </div>
      } />
      <ul className="brand-list">
        {brands.map((brand) => {
          const done = brand.progress.filter((step) => step.state === "done").length;
          return (
            <li key={brand.id}>
              <Link to={`/marka/${brand.id}/przyplyw`} className="brand-row">
                <span className="brand-dot brand-dot-large" style={{ background: brand.colors.primary }} />
                <span className="brand-row-main">
                  <strong>{brand.name}</strong>
                  <span>{brand.niche}</span>
                </span>
                <span className="brand-row-progress">{done} z {brand.progress.length} kroków</span>
              </Link>
            </li>
          );
        })}
      </ul>
    </>
  );
}

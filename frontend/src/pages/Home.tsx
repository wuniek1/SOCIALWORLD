import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { nameOf, useCatalog } from "../catalog";
import fala from "../assets/brand/fala.jpg";
import { Button, ErrorNotice, Loading } from "../components/ui";
import type { Welcome, WaveState } from "../types";
import { useLoad } from "../useLoad";

const today = new Intl.DateTimeFormat("pl-PL", { weekday: "long", day: "numeric", month: "long" });
const when = new Intl.DateTimeFormat("pl-PL", { weekday: "long", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

const STATE: Record<WaveState, string> = {
  done: "gotowe", todo: "do zrobienia", running: "w toku", waiting: "czeka na Ciebie", error: "błąd",
};

function decisions(count: number): string {
  if (count === 1) return "Czeka na Ciebie 1 decyzja";
  const few = count % 10 >= 2 && count % 10 <= 4 && (count % 100 < 12 || count % 100 > 14);
  return `Czeka na Ciebie ${count} ${few ? "decyzje" : "decyzji"}`;
}

function summary(data: Welcome): string {
  if (data.brands.length === 0) return "Zbudujmy Twoją pierwszą markę. Opiszesz ją w kilku krokach, a Studio dobierze Załogę.";
  const next = data.upcoming[0];
  const parts = [data.waiting.length ? decisions(data.waiting.length) : "Nic nie czeka na Twoją decyzję"];
  parts.push(next ? `najbliższa publikacja: ${when.format(new Date(next.start))}` : "żadna publikacja nie jest zaplanowana");
  return `${parts.join(", ")}.`;
}

function NameForm({ initial, onSaved }: { initial: string; onSaved: () => void }) {
  const [name, setName] = useState(initial);
  const [error, setError] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    try {
      await api.saveProfile(name);
      onSaved();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <form className="name-form" onSubmit={submit}>
      <label htmlFor="profile-name">Jak masz na imię?</label>
      <div className="row">
        <input id="profile-name" value={name} onChange={(e) => setName(e.target.value)} maxLength={40} autoFocus
          placeholder="np. Adam" autoComplete="given-name" />
        <Button type="submit" disabled={!name.trim()}>Zapisz</Button>
      </div>
      <p className="muted">Imię zostaje tylko na tym komputerze. Hasło nie jest potrzebne.</p>
      {error && <ErrorNotice message={error} />}
    </form>
  );
}

export function Home() {
  const { data, error, reload } = useLoad(() => api.welcome(), []);
  const catalog = useCatalog();
  const [renaming, setRenaming] = useState(false);

  if (error) return <ErrorNotice message={error} />;
  if (!data) return <Loading />;
  const asking = !data.name || renaming;

  return (
    <div className="welcome">
      <section className="hero">
        <img className="hero-wave" src={fala} alt="" />
        <div className="hero-text">
          <p className="kicker">{today.format(new Date())}</p>
          {asking ? (
            <NameForm initial={data.name} onSaved={() => { setRenaming(false); reload(); }} />
          ) : (
            <h1>Witaj, {data.name}.</h1>
          )}
          <p className="hero-motto">Twórz kolejną falę.</p>
          <p>{summary(data)}</p>
          <div className="row">
            <Link to="/nowa-marka" className="button button-dark">{data.brands.length ? "Dodaj markę" : "Utwórz pierwszą markę"}</Link>
            <Link to="/przenies" className="button button-secondary">Przenieś markę</Link>
            {!asking && <Button variant="quiet" onClick={() => setRenaming(true)}>Zmień imię</Button>}
          </div>
        </div>
      </section>

      {data.brands.length > 0 && (
        <div className="welcome-body">
          <div className="welcome-columns">
            <section className="card">
              <h2>Czeka na Ciebie</h2>
              {data.waiting.length === 0 && <p className="muted">Wszystko zrobione. Załoga pracuje albo czeka na nowe tematy.</p>}
              <ul className="flow-list">
                {data.waiting.map((entry) => (
                  <li key={entry.link + entry.title}>
                    <Link to={entry.link}><strong className="clamp-2" title={entry.title}>{entry.title}</strong></Link>
                    <span className="muted clamp-2" title={entry.detail}>{entry.brand}{entry.detail ? ` · ${entry.detail}` : ""}</span>
                  </li>
                ))}
              </ul>
            </section>
            <section className="card">
              <h2>Najbliższe publikacje</h2>
              {data.upcoming.length === 0 && <p className="muted">Nic nie jest zaplanowane. Zaplanujesz w High Tide.</p>}
              <ul className="flow-list">
                {data.upcoming.map((event) => (
                  <li key={event.link + event.start + event.title}>
                    <Link to={event.link}><strong className="clamp-2" title={event.title}>{event.title}</strong></Link>
                    <span className="muted">{event.brand} · {nameOf(catalog.platforms, event.platform)} · {when.format(new Date(event.start))}</span>
                  </li>
                ))}
              </ul>
            </section>
          </div>

          <h2 className="section-title">Twoje marki</h2>
          <ul className="brand-cards">
            {data.brands.map((brand) => (
              <li key={brand.id}>
                <Link to={`/marka/${brand.id}/przyplyw`} className="brand-card">
                  <span className="brand-card-head">
                    <span className="brand-dot" style={{ background: brand.color }} />
                    <strong>{brand.name}</strong>
                  </span>
                  <span className="brand-card-niche">{brand.niche}</span>
                  <ol className="brand-card-wave" aria-label="Fala marki">
                    {brand.wave.map((step) => (
                      <li key={step.name} className={`wave-mini-${step.state}`} title={step.name}>
                        <span className="visually-hidden">{step.name}: {STATE[step.state]}</span>
                      </li>
                    ))}
                  </ol>
                  <span className="brand-card-go">
                    {brand.waiting ? `${brand.waiting} do decyzji · ` : ""}{brand.running ? `${brand.running} w toku · ` : ""}Przypływ →
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

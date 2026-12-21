import { useState, type FormEvent } from "react";
import { api } from "../api";
import { useCatalog } from "../catalog";
import { Badge, Button, ErrorNotice, Loading, PageHeader } from "../components/ui";
import { useLoad } from "../useLoad";
import type { IntegrationStatus, Provider } from "../types";

const STATUS: Record<string, { label: string; tone: "neutral" | "ok" | "warn" | "error" }> = {
  not_connected: { label: "Niepodłączone", tone: "neutral" },
  unchecked: { label: "Niesprawdzone", tone: "warn" },
  connected: { label: "Połączono", tone: "ok" },
  error: { label: "Błąd", tone: "error" },
};

export function IntegrationsPage() {
  const { providers, provider_categories } = useCatalog();
  const { data: statuses, setData, error } = useLoad(() => api.integrations(), []);

  if (error) return <ErrorNotice message={error} />;
  if (!statuses) return <Loading />;

  const update = (next: IntegrationStatus) =>
    setData(statuses.map((item) => (item.provider === next.provider ? next : item)));

  return (
    <>
      <PageHeader title="Integracje"
        lead="Wszystkie połączenia w jednym miejscu. Klucze są szyfrowane i zostają na tym komputerze." />
      {Object.entries(provider_categories).map(([category, title]) => (
        <section key={category}>
          <h2 className="section-title">{title}</h2>
          <div className="integration-grid">
            {providers.filter((p) => p.category === category).map((provider) => (
              <IntegrationCard key={provider.key} provider={provider}
                status={statuses.find((s) => s.provider === provider.key)!} onUpdate={update} />
            ))}
          </div>
        </section>
      ))}
    </>
  );
}

type CardProps = { provider: Provider; status: IntegrationStatus; onUpdate: (status: IntegrationStatus) => void };

function IntegrationCard({ provider, status, onUpdate }: CardProps) {
  const [secret, setSecret] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState(false);
  const state = STATUS[status.status];
  const showForm = status.status === "not_connected" || editing;

  async function run(action: () => Promise<IntegrationStatus | void>) {
    setBusy(true);
    setError("");
    try {
      const result = await action();
      onUpdate(result ?? { provider: provider.key, status: "not_connected", message: "", hint: "", checked_at: null });
      setSecret("");
      setEditing(false);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function save(event: FormEvent) {
    event.preventDefault();
    if (secret.trim().length < 8) return setError("Wklej cały klucz.");
    run(() => api.saveKey(provider.key, secret));
  }

  return (
    <article className="card integration">
      <header>
        <h3>{provider.name}</h3>
        {provider.available ? <Badge tone={state.tone}>{state.label}</Badge> : <Badge>Wkrótce</Badge>}
      </header>
      <p>{provider.gives}</p>
      {provider.required && status.status !== "connected" && (
        <p className="notice notice-warn">Wymagane do pisania i researchu.</p>
      )}
      {status.message && status.status !== "connected" && <p className="notice notice-error">{status.message}</p>}
      {status.status === "connected" && <p className="muted">Klucz {status.hint}</p>}
      {error && <ErrorNotice message={error} />}

      {!provider.available && <p className="muted small">{provider.needs}</p>}
      {provider.available && (showForm ? (
        <form className="key-form" onSubmit={save}>
          <label className="field">
            <span className="field-label">Klucz</span>
            <span className="field-hint">{provider.needs}</span>
            <input type="password" value={secret} onChange={(e) => setSecret(e.target.value)} autoComplete="off"
              placeholder="Wklej klucz" />
          </label>
          <div className="row">
            <Button type="submit" disabled={busy}>{busy ? "Sprawdzam…" : "Zapisz i sprawdź"}</Button>
            {editing && <Button type="button" variant="quiet" onClick={() => setEditing(false)}>Anuluj</Button>}
          </div>
          <a href={provider.help_url} target="_blank" rel="noreferrer">Gdzie znajdę klucz?</a>
        </form>
      ) : (
        <div className="row">
          <Button variant="secondary" disabled={busy} onClick={() => run(() => api.checkKey(provider.key))}>
            {busy ? "Sprawdzam…" : "Sprawdź ponownie"}
          </Button>
          <Button variant="quiet" onClick={() => setEditing(true)}>Zmień klucz</Button>
          <Button variant="quiet" disabled={busy} onClick={() => run(() => api.disconnect(provider.key))}>Odłącz</Button>
        </div>
      ))}
    </article>
  );
}

import { useState, type FormEvent } from "react";
import { useOutletContext } from "react-router-dom";
import { api } from "../api";
import type { BrandContext } from "../components/Layout";
import { Badge, Button, ErrorNotice, Field, Loading, PageHeader, Toggle } from "../components/ui";
import { useLoad } from "../useLoad";

const SOURCES: Record<string, string> = {
  brand_dna: "Brand DNA",
  user: "Dodane przez Ciebie",
  decision: "Twoje decyzje",
  results: "Wyniki publikacji",
  control: "Kontrola jakości",
};

export function MemoryPage() {
  const { brand } = useOutletContext<BrandContext>();
  const { data: entries, error, reload } = useLoad(() => api.memory(brand.id), [brand.id]);
  const [text, setText] = useState("");
  const [actionError, setActionError] = useState("");

  async function act(action: () => Promise<unknown>) {
    setActionError("");
    try {
      await action();
      await reload();
    } catch (e) {
      setActionError((e as Error).message);
    }
  }

  async function add(event: FormEvent) {
    event.preventDefault();
    if (text.trim().length < 3) return setActionError("Wpisz zasadę, co najmniej 3 znaki.");
    await act(() => api.addMemory(brand.id, "rule", text));
    setText("");
  }

  if (error) return <ErrorNotice message={error} />;
  if (!entries) return <Loading />;

  return (
    <>
      <PageHeader title="Pamięć marki"
        lead="Zasady i wnioski, które każdy agent dostaje przy pracy. System będzie je proponował sam, a Ty decydujesz, co zostaje." />
      {actionError && <ErrorNotice message={actionError} />}

      <form className="card inline-form" onSubmit={add}>
        <Field label="Nowa zasada" value={text} onChange={setText} maxLength={600}
          placeholder="np. Zawsze kończ opis pytaniem do odbiorców" />
        <Button type="submit">Dodaj</Button>
      </form>

      <section className="card">
        <h2>Czego nauczył się system</h2>
        {entries.length === 0 ? (
          <p className="field-hint">Pamięć jest pusta. Dodaj zasady powyżej albo w Brand DNA.</p>
        ) : (
          <ul className="memory-list">
            {entries.map((entry) => (
              <li key={entry.id} className={entry.status === "off" ? "agent-off" : ""}>
                <div className="agent-main">
                  <strong>{entry.text}</strong>
                  <span><Badge>{SOURCES[entry.source] ?? entry.source}</Badge></span>
                </div>
                <Toggle label="Zasada aktywna" checked={entry.status === "active"}
                  onChange={(on) => act(() => api.setMemory(brand.id, entry.id, on ? "active" : "off"))} />
                {entry.source !== "brand_dna" && (
                  <Button variant="quiet" onClick={() => act(() => api.deleteMemory(brand.id, entry.id))}>Usuń</Button>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  );
}

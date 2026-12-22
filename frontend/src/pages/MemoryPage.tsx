import { useState, type FormEvent } from "react";
import { Link, useOutletContext } from "react-router-dom";
import { api } from "../api";
import { Icon } from "../components/Icon";
import type { BrandContext } from "../components/Layout";
import { Button, ConfirmButton, ErrorNotice, Field, Loading, PageHeader, Popover, Toggle } from "../components/ui";
import { isSolid } from "../memory";
import type { MemoryEntry } from "../types";
import { useLoad } from "../useLoad";

const SOURCES: Record<string, string> = {
  brand_dna: "Brand DNA",
  user: "Dodane przez Ciebie",
  decision: "Twoje decyzje",
  results: "Wyniki publikacji",
  control: "Kontrola jakości",
  import: "Przeniesione z marką",
  first_wave: "Z kreatora marki",
  brand_guide: "Z materiałów marki",
  way: "Zaproponowane przez Załogę",
};

const SHOWN = 10;
const YES = "Tak: ";
const NO = "Unikaj: ";

type Mark = "yes" | "no" | "liked" | "disliked" | "own" | "insight" | "way";
const GROUPS: { mark: Mark; symbol: string; title: string; has: (entry: MemoryEntry) => boolean }[] = [
  { mark: "liked", symbol: "✓", title: "Teksty, które lubimy", has: (entry) => entry.kind === "liked" },
  { mark: "disliked", symbol: "✕", title: "Teksty, których nie chcemy", has: (entry) => entry.kind === "disliked" },
  { mark: "yes", symbol: "✓", title: "Tak mówimy", has: (entry) => entry.text.startsWith(YES) },
  { mark: "no", symbol: "✕", title: "Tego unikamy", has: (entry) => entry.text.startsWith(NO) },
  { mark: "way", symbol: "~", title: "Jak opowiadamy", has: (entry) => entry.kind === "way" },
  { mark: "insight", symbol: "↗", title: "Co działa", has: (entry) => entry.kind === "insight" },
  { mark: "own", symbol: "+", title: "Dodane zasady", has: () => true },
];

/** Treść bez „Tak:” i „Unikaj:”, bo mówi to nagłówek grupy, i zawsze od wielkiej litery. */
function wording(text: string): string {
  const bare = text.startsWith(YES) ? text.slice(YES.length) : text.startsWith(NO) ? text.slice(NO.length) : text;
  return bare.charAt(0).toLocaleUpperCase("pl") + bare.slice(1);
}

type Act = (action: () => Promise<unknown>) => Promise<boolean>;

/** Pamięć marki w grupach: krótka lista zasad, a źródło, przełącznik i usuwanie dopiero po kliknięciu zasady. */
export function MemoryPage() {
  const { brand } = useOutletContext<BrandContext>();
  const { data: entries, error, reload } = useLoad(() => api.memory(brand.id), [brand.id]);
  const [actionError, setActionError] = useState("");

  const act: Act = async (action) => {
    setActionError("");
    try {
      await action();
      await reload();
      return true;
    } catch (e) {
      setActionError((e as Error).message);
      return false;
    }
  };

  if (error) return <ErrorNotice message={error} />;
  if (!entries) return <Loading />;

  const groups = GROUPS.map((group) => ({ ...group, entries: entries.filter((entry) => GROUPS.find(({ has }) => has(entry)) === group) }))
    .filter((group) => group.entries.length > 0);

  return (
    <>
      <PageHeader title="Pamięć marki" lead="Zasady i wnioski, które każdy agent dostaje przy pracy."
        action={
          <div className="row">
            <Popover align="right" className="button button-secondary" label={<><Icon name="plus" size={16} /> Dodaj wzorzec</>}>
              {(close) => <NewSample onAdd={async (kind, text, reason) => {
                if (await act(() => api.addMemory(brand.id, kind, text, reason))) close();
              }} />}
            </Popover>
            <Popover align="right" className="button button-primary" label={<><Icon name="plus" size={16} /> Dodaj zasadę</>}>
              {(close) => <NewRule onAdd={async (text) => { if (await act(() => api.addMemory(brand.id, "rule", text))) close(); }} />}
            </Popover>
          </div>
        } />
      {actionError && <ErrorNotice message={actionError} />}
      {groups.length === 0 && <p className="empty">Pamięć jest pusta. Dodaj pierwszą zasadę albo uzupełnij głos marki w Brand Compass.</p>}
      <div className="memory-grid">
        {groups.map((group) => <Group key={group.mark} brandId={brand.id} act={act} {...group} />)}
      </div>
    </>
  );
}

function NewRule({ onAdd }: { onAdd: (text: string) => Promise<void> }) {
  const [text, setText] = useState("");

  function add(event: FormEvent) {
    event.preventDefault();
    onAdd(text.trim());
  }

  return (
    <form onSubmit={add}>
      <Field label="Nowa zasada" multiline value={text} onChange={setText} maxLength={600} autoFocus
        placeholder="np. Zawsze kończ opis pytaniem do odbiorców" />
      <Button type="submit" disabled={text.trim().length < 3}>Dodaj</Button>
    </form>
  );
}

/** Prawdziwy tekst z oceną i powodem. Uczy autorów, jak mówić, ale nie jest zasadą. */
function NewSample({ onAdd }: { onAdd: (kind: "liked" | "disliked", text: string, reason: string) => Promise<void> }) {
  const [kind, setKind] = useState<"liked" | "disliked">("liked");
  const [text, setText] = useState("");
  const [reason, setReason] = useState("");

  return (
    <form onSubmit={(event) => { event.preventDefault(); onAdd(kind, text.trim(), reason.trim()); }}>
      <label className="field">
        <span className="field-label">Ocena</span>
        <select value={kind} onChange={(e) => setKind(e.target.value as "liked" | "disliked")}>
          <option value="liked">Tak, lubię</option>
          <option value="disliked">Nie, tak nie chcę</option>
        </select>
      </label>
      <Field label="Prawdziwy tekst" multiline value={text} onChange={setText} maxLength={2000} autoFocus
        placeholder="Post, wiadomość albo opis, Twój lub cudzy" />
      <Field label="Dlaczego (opcjonalnie)" value={reason} onChange={setReason} maxLength={300}
        placeholder="np. Mówi prosto i nie udaje" />
      <p className="muted small">Załoga uczy się z niego, jak mówić. Nie przepisze zdań ani haseł.</p>
      <Button type="submit" disabled={text.trim().length < 3}>Dodaj</Button>
    </form>
  );
}

function Group({ brandId, act, mark, symbol, title, entries }: {
  brandId: string; act: Act; mark: Mark; symbol: string; title: string; entries: MemoryEntry[];
}) {
  const [all, setAll] = useState(false);
  const off = entries.filter((entry) => entry.status === "off").length;

  return (
    <section className={`card memory-group memory-${mark}`}>
      <h2>{title} <span className="muted small">{entries.length}{off > 0 && ` · wyłączone: ${off}`}</span></h2>
      <ul>
        {entries.slice(0, all ? undefined : SHOWN).map((entry) => (
          <li key={entry.id}>
            <details className={entry.status === "off" ? "memory-off" : ""} name="zasada">
              <summary>
                <span className="memory-mark" aria-hidden>{symbol}</span>
                <span>{wording(entry.text)}</span>
                {!isSolid(entry) && <span className="muted small">Do sprawdzenia</span>}
                {entry.status === "off" && <span className="muted small">Wyłączona</span>}
              </summary>
              <div className="memory-details">
                {entry.reason && <p>Dlaczego: {entry.reason}</p>}
                <span className="muted small">{SOURCES[entry.source] ?? entry.source}</span>
                <Toggle label={entry.kind === "liked" || entry.kind === "disliked" ? "Uczy Załogę" : "Zasada aktywna"} checked={entry.status === "active"}
                  onChange={(on) => act(() => api.setMemory(brandId, entry.id, on ? "active" : "off"))} />
                {entry.source === "brand_dna"
                  ? <Link to="../marka">Zmień w Brand Compass</Link>
                  : <ConfirmButton label="Usuń" question="Usunąć ten wpis?" onConfirm={() => act(() => api.deleteMemory(brandId, entry.id))} />}
              </div>
            </details>
          </li>
        ))}
      </ul>
      {entries.length > SHOWN && (
        <Button variant="quiet" onClick={() => setAll(!all)}>{all ? "Pokaż mniej" : `Pokaż wszystkie (${entries.length})`}</Button>
      )}
    </section>
  );
}

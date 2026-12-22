import { useEffect, useRef, useState } from "react";
import { api, type LogoOwner } from "../api";
import { formatUsd } from "../format";
import type { LogoChoice, LogoMark } from "../types";
import { useLoad } from "../useLoad";
import { Button, ErrorNotice, Field, Loading } from "./ui";

const POLL_MS = 2500;
const VIEWS = [
  { kind: "main", label: "Jasne tło" },
  { kind: "dark", label: "Ciemne tło" },
  { kind: "icon", label: "Awatar" },
  { kind: "graphic", label: "Grafika" },
] as const;

/** Kreator logo: propozycje znaku, układ z nazwą, poprawki i podgląd w użyciu. Wybór zapisuje ekran, który go pokazuje. */
export function LogoStudio({ owner, choice, onChange, onWorked }: {
  owner: LogoOwner; choice: LogoChoice | null; onChange: (choice: LogoChoice) => void; onWorked?: () => void;
}) {
  const { data, setData, error: loadError, reload } = useLoad(() => api.logoProject(owner), [owner]);
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const working = data?.status === "working";
  const wasWorking = useRef(false);

  useEffect(() => {
    if (!working) return;
    const timer = setInterval(reload, POLL_MS);
    return () => clearInterval(timer);
  }, [working, reload]);

  useEffect(() => {
    if (wasWorking.current && !working) onWorked?.();
    wasWorking.current = working;
  }, [working, onWorked]);

  if (!data) return loadError ? <ErrorNotice message={loadError} /> : <Loading />;
  const picked = data.marks.find((mark) => mark.id === choice?.mark);
  const layout = choice?.layout ?? data.layouts[0].key;

  async function run(action: () => ReturnType<typeof api.logoProject>) {
    setError("");
    try {
      setData(await action());
    } catch (e) {
      setError((e as Error).message);
    }
  }

  const option = (mark: LogoMark | null) => {
    const id = mark?.id ?? "";
    const on = id === choice?.mark;
    return (
      <button key={id} type="button" role="radio" aria-checked={on} className={`style-choice logo-option${on ? " style-choice-on" : ""}`}
        onClick={() => onChange({ mark: id, layout })}>
        <span className="logo-option-picture"><img src={api.logoPreviewUrl(owner, "main", { mark: id, layout })} alt="" /></span>
        <strong>{mark?.title ?? "Sama nazwa"}{on && " ✓"}</strong>
        <span className="muted small">{mark ? mark.idea : "Font marki, bez znaku i bez kosztów."}</span>
        {mark && <span className="muted small">{mark.source}</span>}
      </button>
    );
  };

  return (
    <div className="look logo-studio">
      <div>
        <div className="logo-options" role="radiogroup" aria-label="Propozycje logo">
          {option(null)}
          {data.marks.map(option)}
        </div>
        {working && <p className="notice notice-info" role="status">Grafik projektuje znaki. Zwykle trwa to do trzech minut, a gotowe pojawiają się tutaj po kolei.</p>}
        {(error || (!working && data.error)) && <ErrorNotice message={error || data.error} />}
        <div className="row">
          <Button type="button" variant={data.marks.length ? "secondary" : "primary"} disabled={working}
            onClick={() => run(() => api.proposeLogos(owner))}>
            {working ? "Projektuję…" : data.marks.length ? "Pokaż inne znaki" : "Zaprojektuj znaki"}
          </Button>
          <span className="muted small">Około {formatUsd(data.round_usd)} za rundę.</span>
        </div>
        {!data.painter && <p className="muted small">Rysuje sam Claude. Po podłączeniu OpenAI w Integracjach dojdą znaki bardziej ilustracyjne.</p>}
        {picked && (
          <section className="card logo-refine">
            <h2>Popraw znak „{picked.title}”</h2>
            <Field label="Co zmienić?" multiline value={note} onChange={setNote} maxLength={400}
              placeholder="np. Grubsze linie, mniejsze słońce, bez ucha po prawej" />
            <div className="row">
              <Button type="button" variant="secondary" disabled={working || note.trim().length < 3}
                onClick={() => run(async () => {
                  const next = await api.refineLogo(owner, picked.id, note);
                  setNote("");
                  return next;
                })}>Popraw znak</Button>
              <span className="muted small">Około {formatUsd(data.refine_usd)}. Obecny znak zostaje na liście.</span>
            </div>
          </section>
        )}
        <p className="notice notice-warn"><strong>Sprawdź znak, zanim go ogłosisz.</strong> Studio nie wie, czy jest podobny do
          cudzego. Obejrzyj podobne w <a href="https://www.tmdn.org/tmview/" target="_blank" rel="noreferrer">TMview</a>, a przed
          rejestracją zapytaj rzecznika patentowego.</p>
      </div>
      <aside>
        {!choice && <p className="muted">Wybierz logo z listy, a zobaczysz je na jasnym i ciemnym tle, na awatarze i grafice.</p>}
        {choice && picked && (
          <div className="segmented" role="group" aria-label="Układ logo">
            {data.layouts.map(({ key, name }) => (
              <button key={key} type="button" aria-pressed={key === layout} onClick={() => onChange({ ...choice, layout: key })}>{name}</button>
            ))}
          </div>
        )}
        {choice && VIEWS.map(({ kind, label }) => (
          <figure key={kind} className={`logo-view logo-view-${kind}`}>
            <img src={api.logoPreviewUrl(owner, kind, choice)} alt={`Podgląd logo: ${label}`} />
            <figcaption>{label}</figcaption>
          </figure>
        ))}
      </aside>
    </div>
  );
}

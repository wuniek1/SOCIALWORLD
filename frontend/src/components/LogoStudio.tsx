import { useEffect, useRef, useState } from "react";
import { api, type LogoOwner } from "../api";
import { formatUsd } from "../format";
import type { LogoChoice, LogoMark, LogoProject } from "../types";
import { useLoad } from "../useLoad";
import { Button, ErrorNotice, Field, Loading } from "./ui";

const POLL_MS = 2500;
const ARTISTS: Record<LogoProject["artist"], string> = {
  recraft: "Claude pisze brief, a cztery znaki rysuje Recraft. Wybierasz sam, bez jurora. Nazwa jest złożona fontem marki.",
  openai: "Rysują Claude i ChatGPT. Z kluczem Recraft w Integracjach wszystkie znaki narysuje Recraft.",
  claude: "Rysuje sam Claude. Po podłączeniu OpenAI w Integracjach dojdą znaki z ChatGPT, a z kluczem Recraft wszystkie narysuje Recraft.",
};
const VIEWS = [
  { kind: "main", label: "Jasne tło" },
  { kind: "dark", label: "Ciemne tło" },
  { kind: "icon", label: "Awatar" },
  { kind: "graphic", label: "Grafika" },
] as const;

/** Kreator logo: propozycje znaku, układ z nazwą, poprawki i podgląd w użyciu. Wybór zapisuje ekran, który go pokazuje.
 * Ponowne kliknięcie wybranego logo cofa wybór. nameByDefault: bez wyboru logo jest samą nazwą (First Wave). */
export function LogoStudio({ owner, choice, onChange, onWorked, nameByDefault = false }: {
  owner: LogoOwner; choice: LogoChoice | null; onChange: (choice: LogoChoice | null) => void; onWorked?: () => void;
  nameByDefault?: boolean;
}) {
  const { data, setData, error: loadError, reload } = useLoad(() => api.logoProject(owner), [owner]);
  const [note, setNote] = useState("");
  const [style, setStyle] = useState("");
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
  const current = data.marks.filter((mark) => !mark.past);
  const folded = [
    { label: "Pozostałe z tej rundy", marks: current.filter((mark) => mark.aside) },
    { label: "Wcześniejsze propozycje", marks: data.marks.filter((mark) => mark.past) },
  ].filter(({ marks }) => marks.length);
  const layout = choice?.layout ?? data.layouts[0].key;
  const nameOnly: LogoChoice = { mark: "", layout };
  const nameChosen = choice?.mark === "";
  const shown = choice ?? (nameByDefault ? nameOnly : null);

  async function run(action: () => ReturnType<typeof api.logoProject>) {
    setError("");
    try {
      setData(await action());
    } catch (e) {
      setError((e as Error).message);
    }
  }

  const picture = (look: LogoChoice) => (
    <span className="logo-option-picture"><img src={api.logoPreviewUrl(owner, "main", look)} alt="" /></span>
  );
  const option = ({ id, title, idea, source, score, reason, weak }: LogoMark) => {
    const on = id === choice?.mark;
    return (
      <button key={id} type="button" aria-pressed={on} className={`style-choice logo-option${on ? " style-choice-on" : ""}`}
        onClick={() => onChange(on ? null : { mark: id, layout })}>
        {picture({ mark: id, layout })}
        <strong>{title}{on && " ✓"}</strong>
        <span className="muted small">{idea}</span>
        {score !== null && <span className="small"><strong>{weak ? "Słabsze" : "Polecane"} · {score}/100.</strong> {reason}</span>}
        <span className="muted small">{source}</span>
      </button>
    );
  };

  return (
    <div className="look logo-studio">
      <div>
        <div className="logo-options" role="group" aria-label="Propozycje logo">
          <div className={`logo-option logo-name${nameChosen ? " logo-name-on" : ""}`}>
            {picture(nameOnly)}
            <strong>Sama nazwa{nameChosen && " ✓"}</strong>
            <span className="muted small">{nameByDefault ? "Tak zostanie, jeśli nie wybierzesz znaku." : "Font marki, bez znaku i bez kosztów."}</span>
            {!nameByDefault && (
              <Button type="button" variant="quiet" onClick={() => onChange(nameChosen ? null : nameOnly)}>
                {nameChosen ? "Cofnij wybór" : "Użyj samej nazwy"}
              </Button>
            )}
          </div>
          {current.filter((mark) => !mark.aside).map(option)}
        </div>
        {folded.map(({ label, marks }) => (
          <details key={label} className="logo-others">
            <summary>{label} ({marks.length})</summary>
            <div className="logo-options" role="group" aria-label={label}>{marks.map(option)}</div>
          </details>
        ))}
        {!working && data.marks[0]?.weak && (
          <p className="notice notice-info">W tej rundzie juror nie ma faworyta. Najlepsze propozycje są pierwsze na liście, a powód oceny
            jest pod każdą. Możesz wybrać, poprawić albo zamówić nowe, które uwzględnią te uwagi.</p>
        )}
        {working && <p className="notice notice-info" role="status">Grafik projektuje logo. Trwa to kilka minut, a propozycje pojawią się tutaj razem.</p>}
        {(error || (!working && data.error)) && <ErrorNotice message={error || data.error} />}
        {!data.marks.length && !working && <p><strong>Następny krok: zaprojektuj logo.</strong> Powstaną różne rodzaje, a Ty wybierzesz jeden albo zostaniesz przy samej nazwie.</p>}
        {picked && <p className="muted small">Kliknij wybrane logo jeszcze raz, żeby cofnąć wybór.</p>}
        {data.styles.length > 0 && (
          <div className="logo-styles" role="group" aria-label="Styl znaków">
            {data.styles.map(({ key, name, hint }) => (
              <button key={key} type="button" aria-pressed={key === style} disabled={working}
                className={`style-choice${key === style ? " style-choice-on" : ""}`} onClick={() => setStyle(key)}>
                <strong>{name}{key === style && " ✓"}</strong>
                <span className="muted small">{hint}</span>
              </button>
            ))}
          </div>
        )}
        <div className="row">
          <Button type="button" variant={data.marks.length ? "secondary" : "primary"} disabled={working || (data.styles.length > 0 && !style)}
            onClick={() => run(() => api.proposeLogos(owner, style || undefined))}>
            {working ? "Projektuję…" : data.marks.length ? "Pokaż inne" : "Zaprojektuj logo"}
          </Button>
          <span className="muted small">{data.styles.length > 0 && !style && "Najpierw wybierz styl. "}Około {formatUsd(data.round_usd)} za rundę.</span>
        </div>
        <p className="muted small">{ARTISTS[data.artist]}</p>
        {picked && (
          <section className="card logo-refine">
            <h2>Popraw logo „{picked.title}”</h2>
            <Field label="Co zmienić?" multiline value={note} onChange={setNote} maxLength={400}
              placeholder="np. Grubsze linie, mniejsze słońce, bez ucha po prawej" />
            <div className="row">
              <Button type="button" variant="secondary" disabled={working || note.trim().length < 3}
                onClick={() => run(async () => {
                  const next = await api.refineLogo(owner, picked.id, note);
                  setNote("");
                  return next;
                })}>Popraw logo</Button>
              <span className="muted small">Około {formatUsd(data.refine_usd)}. Obecne logo zostaje na liście.</span>
            </div>
          </section>
        )}
        <p className="notice notice-warn"><strong>Sprawdź znak, zanim go ogłosisz.</strong> Studio nie wie, czy jest podobny do
          cudzego. Obejrzyj podobne w <a href="https://www.tmdn.org/tmview/" target="_blank" rel="noreferrer">TMview</a>, a przed
          rejestracją zapytaj rzecznika patentowego.</p>
      </div>
      <aside>
        {!shown && <p className="muted">{data.marks.length ? "Wybierz logo z listy, a zobaczysz je" : "Gdy wybierzesz logo, zobaczysz je tutaj"} na jasnym i ciemnym tle, na awatarze i grafice.</p>}
        {choice && picked && !picked.whole && (
          <div className="segmented" role="group" aria-label="Układ logo">
            {data.layouts.map(({ key, name }) => (
              <button key={key} type="button" aria-pressed={key === layout} onClick={() => onChange({ ...choice, layout: key })}>{name}</button>
            ))}
          </div>
        )}
        {shown && VIEWS.map(({ kind, label }) => (
          <figure key={kind} className={`logo-view logo-view-${kind}`}>
            <img src={api.logoPreviewUrl(owner, kind, shown)} alt={`Podgląd logo: ${label}`} />
            <figcaption>{label}</figcaption>
          </figure>
        ))}
      </aside>
    </div>
  );
}

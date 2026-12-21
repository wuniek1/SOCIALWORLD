import { useRef, useState, type FormEvent } from "react";
import { useOutletContext } from "react-router-dom";
import { api } from "../api";
import { ColorsEditor } from "../components/BrandSections";
import type { BrandContext } from "../components/Layout";
import { Button, ErrorNotice, Loading, PageHeader } from "../components/ui";
import { useLoad } from "../useLoad";
import type { Branding, DesignProposal, FontRole, LogoKind, StyleOption, TextCase, Tuning, Voice } from "../types";

const LOGO_HINTS: Record<LogoKind, string> = {
  main: "Do raportów PDF, grafik i miniatur.",
  dark: "Jasna wersja na ciemne zdjęcia i tła.",
  icon: "Sam znak, do awatarów i małych miejsc.",
};

export function BrandingPage() {
  const { brand, reload } = useOutletContext<BrandContext>();
  const { data, setData, error } = useLoad(() => api.branding(brand.id), [brand.id]);

  if (error) return <ErrorNotice message={error} />;
  if (!data) return <Loading />;

  return (
    <>
      <PageHeader title="Branding"
        lead="Logo, kolory i fonty marki. Agenci dostają kolory i fonty razem z Brand DNA, a logo trafia na raporty PDF i do produkcji." />
      <section>
        <h2 className="section-title">Logo</h2>
        <div className="logo-grid">
          {data.logos.map((logo) => (
            <LogoCard key={logo.kind} brandId={brand.id} kind={logo.kind} label={logo.label} present={logo.present}
              onChange={setData} />
          ))}
        </div>
      </section>
      <VisualStyle brandId={brand.id} style={data.style} onChange={setData} />
      <DesignProposalPanel brandId={brand.id} branding={data} onChange={setData} />
      <GraphicLayouts brandId={brand.id} branding={data} onChange={setData} />
      <MotionStyles brandId={brand.id} branding={data} onChange={setData} />
      <CaptionStyles brandId={brand.id} branding={data} onChange={setData} />
      <TuningForm key={JSON.stringify(data.tuning)} brandId={brand.id} tuning={data.tuning} onChange={setData} />
      <StyleForm key={data.fonts.map((font) => font.own_file).join()} brandId={brand.id} branding={data} onSaved={async (next) => { setData(next); await reload(); }} />
      <section>
        <h2 className="section-title">Własne pliki fontów</h2>
        <p className="muted">Masz font, którego nie ma na liście? Wgraj plik TTF albo OTF. Zastąpi wybór z listy.</p>
        <div className="font-files">
          {data.fonts.map((font) => (
            <FontFile key={font.role} brandId={brand.id} role={font.role} label={font.label}
              name={font.own_file ? font.name : ""} onChange={setData} />
          ))}
        </div>
      </section>
      <VoicePicker brandId={brand.id} current={data.voice} onChange={setData} />
    </>
  );
}

type LogoProps = { brandId: string; kind: LogoKind; label: string; present: boolean; onChange: (b: Branding) => void };

function LogoCard({ brandId, kind, label, present, onChange }: LogoProps) {
  const input = useRef<HTMLInputElement>(null);
  const [version, setVersion] = useState(Date.now);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function run(action: () => Promise<Branding>) {
    setBusy(true);
    setError("");
    try {
      onChange(await action());
      setVersion(Date.now());
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
      if (input.current) input.current.value = "";
    }
  }

  return (
    <article className="card logo-card">
      <h3>{label}</h3>
      <p className="muted">{LOGO_HINTS[kind]}</p>
      <div className={`logo-preview${kind === "dark" ? " logo-preview-dark" : ""}`}>
        {present ? <img src={api.logoUrl(brandId, kind, version)} alt={label} /> : <span className="muted">Brak pliku</span>}
      </div>
      <input ref={input} type="file" accept="image/png,image/jpeg,image/webp" hidden
        onChange={(e) => { const file = e.target.files?.[0]; if (file) run(() => api.uploadLogo(brandId, kind, file)); }} />
      <div className="row">
        <Button variant="secondary" disabled={busy} onClick={() => input.current?.click()}>
          {busy ? "Wgrywam…" : present ? "Zmień plik" : "Wgraj plik"}
        </Button>
        {present && <Button variant="quiet" disabled={busy} onClick={() => run(() => api.deleteLogo(brandId, kind))}>Usuń</Button>}
      </div>
      {error && <ErrorNotice message={error} />}
    </article>
  );
}

type StyleProps = { brandId: string; branding: Branding; onSaved: (b: Branding) => Promise<void> };

function StyleForm({ brandId, branding, onSaved }: StyleProps) {
  const fontOf = (role: FontRole) => branding.fonts.find((f) => f.role === role)!;
  const [colors, setColors] = useState(branding.colors);
  const [heading, setHeading] = useState(fontOf("heading").name);
  const [body, setBody] = useState(fontOf("body").name);
  const [message, setMessage] = useState({ text: "", error: false });
  const [busy, setBusy] = useState(false);

  async function save(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    try {
      await onSaved(await api.saveBranding(brandId, { colors, heading_font: heading, body_font: body }));
      setMessage({ text: "Zapisano", error: false });
    } catch (e) {
      setMessage({ text: (e as Error).message, error: true });
    } finally {
      setBusy(false);
    }
  }

  const select = (role: FontRole, value: string, set: (name: string) => void) => {
    const font = fontOf(role);
    return (
      <label className="field">
        <span className="field-label">{font.label}</span>
        {font.own_file ? <p className="font-own">{font.name} <span className="muted">(własny plik)</span></p> : (
          <select value={value} onChange={(e) => { set(e.target.value); setMessage({ text: "", error: false }); }}>
            <option value="">Nie wybrano</option>
            {branding.font_choices.map((name) => <option key={name}>{name}</option>)}
          </select>
        )}
      </label>
    );
  };

  return (
    <form onSubmit={save}>
      <h2 className="section-title">Kolory</h2>
      <ColorsEditor colors={colors} onChange={(key, color) => {
        setColors((current) => ({ ...current, [key]: color }));
        setMessage({ text: "", error: false });
      }} />
      <h2 className="section-title">Fonty</h2>
      <p className="muted">Darmowe fonty z polskimi znakami. Agenci użyją ich w projektach grafik i miniatur.</p>
      <div className="font-grid">
        {select("heading", heading, setHeading)}
        {select("body", body, setBody)}
      </div>
      <div className="row save-row">
        <Button type="submit" disabled={busy}>{busy ? "Zapisuję…" : "Zapisz kolory i fonty"}</Button>
        {message.text && <span className={message.error ? "status-error" : "status-ok"} role="status">{message.text}</span>}
      </div>
    </form>
  );
}

type FontProps = { brandId: string; role: FontRole; label: string; name: string; onChange: (b: Branding) => void };

function FontFile({ brandId, role, label, name, onChange }: FontProps) {
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function run(action: () => Promise<Branding>) {
    setBusy(true);
    setError("");
    try {
      onChange(await action());
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
      if (input.current) input.current.value = "";
    }
  }

  return (
    <div className="card font-file">
      <h3>{label}</h3>
      <p>{name || <span className="muted">Font z listy</span>}</p>
      <input ref={input} type="file" accept=".ttf,.otf" hidden
        onChange={(e) => { const file = e.target.files?.[0]; if (file) run(() => api.uploadFont(brandId, role, file)); }} />
      <div className="row">
        <Button variant="secondary" disabled={busy} onClick={() => input.current?.click()}>
          {busy ? "Wgrywam…" : name ? "Zmień plik" : "Wgraj plik fontu"}
        </Button>
        {name && <Button variant="quiet" disabled={busy} onClick={() => run(() => api.deleteFont(brandId, role))}>Usuń</Button>}
      </div>
      {error && <ErrorNotice message={error} />}
    </div>
  );
}

function VoicePicker({ brandId, current, onChange }: {
  brandId: string; current: Branding["voice"]; onChange: (b: Branding) => void;
}) {
  const [voices, setVoices] = useState<Voice[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function choose(id: string) {
    const voice = voices?.find((v) => v.id === id);
    run(async () => onChange(await api.saveVoice(brandId, { voice_id: id, voice_name: voice?.name ?? "" })));
  }

  return (
    <section>
      <h2 className="section-title">Głos lektora</h2>
      <p className="muted">
        Lektor rolek z ElevenLabs. Bez wyboru Studio użyje pierwszego głosu z Twojego konta.
        Obecnie: <strong>{current.name || "pierwszy głos z konta"}</strong>.
      </p>
      {voices === null ? (
        <Button variant="secondary" disabled={busy} onClick={() => run(async () => setVoices(await api.voices(brandId)))}>
          {busy ? "Wczytuję…" : "Wybierz głos z ElevenLabs"}
        </Button>
      ) : (
        <label className="field">
          <span className="field-label">Głos</span>
          <select value={current.id} disabled={busy} onChange={(e) => choose(e.target.value)}>
            <option value="">Pierwszy głos z konta</option>
            {voices.map((voice) => (
              <option key={voice.id} value={voice.id}>{voice.name}{voice.description && ` – ${voice.description}`}</option>
            ))}
          </select>
        </label>
      )}
      <VoiceSettingsForm key={JSON.stringify(current.settings)} brandId={brandId} voice={current} onChange={onChange} />
      {error && <ErrorNotice message={error} />}
    </section>
  );
}

function VisualStyle({ brandId, style, onChange }: {
  brandId: string; style: Branding["style"]; onChange: (b: Branding) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [note, setNote] = useState(style.note);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const room = style.max_images - style.images.length;

  async function run(action: () => Promise<Branding>) {
    setBusy(true);
    setError("");
    try {
      onChange(await action());
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function add(files: File[]) {
    for (const file of files.slice(0, room)) await run(() => api.uploadStyleImage(brandId, file));
    if (input.current) input.current.value = "";
  }

  return (
    <section>
      <h2 className="section-title">Styl wizualny</h2>
      <p className="muted">
        Wzorce i opis stylu prowadzą wszystkie obrazy marki: tła grafik i kadry, od których zaczyna się każda scena
        wideo. Wgraj 3–{style.max_images} obrazów, które wyglądają jak Twoja marka (zdjęcia, kadry, moodboard).
        Generator bierze z nich światło, kolory i nastrój, a nie treść. Liczą się pierwsze 4.
      </p>
      <form className="card style-note" onSubmit={(e) => { e.preventDefault(); run(() => api.saveStyleNote(brandId, note)); }}>
        <label className="field">
          <span className="field-label">Opis stylu</span>
          <textarea value={note} maxLength={1500} rows={3} onChange={(e) => setNote(e.target.value)}
            placeholder="np. Naturalne, ciepłe światło dzienne, ziarno filmu 35 mm, kadry z bliska, dużo przestrzeni. Bez neonów, bez stockowych uśmiechów." />
        </label>
        <Button type="submit" variant="secondary" disabled={busy || note.trim() === style.note}>Zapisz opis</Button>
      </form>
      <ul className="style-gallery">
        {style.images.map((name, index) => (
          <li key={name}>
            <img src={api.styleImageUrl(brandId, name)} alt={`Wzorzec ${index + 1}`} />
            <div className="row">
              <span className="muted">{index < 4 ? `Wzorzec ${index + 1}` : "Zapasowy"}</span>
              <Button variant="quiet" disabled={busy} onClick={() => run(() => api.deleteStyleImage(brandId, name))}>Usuń</Button>
            </div>
          </li>
        ))}
      </ul>
      <input ref={input} type="file" accept="image/png,image/jpeg,image/webp" multiple hidden
        onChange={(e) => add(Array.from(e.target.files ?? []))} />
      {room > 0 && (
        <Button variant="secondary" disabled={busy} onClick={() => input.current?.click()}>
          {busy ? "Wgrywam…" : style.images.length ? "Dodaj wzorce" : "Wgraj wzorce stylu"}
        </Button>
      )}
      {error && <ErrorNotice message={error} />}
    </section>
  );
}

type ChoiceProps = { brandId: string; branding: Branding; onChange: (b: Branding) => void };

/** Wybór jednego z gotowych stylów marki z podglądem rysowanym fontem, kolorami i logo marki. */
function StyleChoice({ title, lead, options, current, preview, save, onChange, wide }: {
  title: string; lead: string; options: StyleOption[]; current: string; preview?: (key: string) => string;
  save: (key: string) => Promise<Branding>; onChange: (b: Branding) => void; wide?: boolean;
}) {
  const [error, setError] = useState("");

  async function choose(key: string) {
    setError("");
    try {
      onChange(await save(key));
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <section>
      <h2 className="section-title">{title}</h2>
      <p className="muted">{lead}</p>
      <div className={`style-choices${wide ? " style-choices-wide" : ""}`} role="radiogroup" aria-label={title}>
        {options.map((option) => {
          const on = option.key === current;
          return (
            <button key={option.key} type="button" role="radio" aria-checked={on}
              className={`card style-choice${on ? " style-choice-on" : ""}`} onClick={() => choose(option.key)}>
              {preview && <img src={preview(option.key)} alt={`Podgląd: ${option.label}`} />}
              <strong>{option.label}{on && " ✓"}</strong>
              <span className="muted">{option.description}</span>
            </button>
          );
        })}
      </div>
      {error && <ErrorNotice message={error} />}
    </section>
  );
}

// Podgląd zależy od fontów, kolorów i logo marki: po ich zmianie obrazki wczytują się na nowo.
const previewVersion = (branding: Branding) =>
  [branding.colors.primary, branding.colors.accent, ...branding.fonts.map((f) => f.name),
    ...branding.logos.map((l) => String(l.present)), ...Object.values(branding.tuning)].join("|");

function GraphicLayouts({ brandId, branding, onChange }: ChoiceProps) {
  return (
    <StyleChoice title="Układ grafik" options={branding.graphic_layouts} current={branding.graphic_layout}
      lead="Układ obowiązuje we wszystkich grafikach marki: karuzelach, okładkach i miniaturach. Tekst omija strefy zasłaniane przez aplikacje serwisów. Nowy układ w gotowych grafikach: w projekcie „Zastosuj układ marki” (bez kosztów)."
      preview={(key) => api.layoutPreviewUrl(brandId, key, previewVersion(branding))}
      save={(key) => api.saveLayout(brandId, key)} onChange={onChange} />
  );
}

function MotionStyles({ brandId, branding, onChange }: ChoiceProps) {
  return (
    <StyleChoice title="Animacja grafik" options={branding.motion_styles} current={branding.motion_style}
      lead="Jak ruszają się animowane grafiki marki: tło (ruch kamery albo żywe tło z Kling) i wjazd tekstu. Animację robisz przy grafice w projekcie („Animuj”)."
      save={(key) => api.saveMotion(brandId, key)} onChange={onChange} />
  );
}

function CaptionStyles({ brandId, branding, onChange }: ChoiceProps) {
  return (
    <StyleChoice title="Napisy w rolkach" options={branding.caption_styles} current={branding.caption_style} wide
      lead="Styl obowiązuje we wszystkich rolkach marki: napisy pojawiają się słowo po słowie razem z lektorem, fontem nagłówków i kolorami marki, z zapasem na przyciski serwisu po prawej. Zmiana stylu w gotowej rolce: „Zmontuj ponownie” (bez kosztów)."
      preview={(key) => api.captionPreviewUrl(brandId, key, previewVersion(branding))}
      save={(key) => api.saveCaptionStyle(brandId, key)} onChange={onChange} />
  );
}

const labelOf = (options: StyleOption[], key: string) => options.find((option) => option.key === key)?.label ?? key;

const TUNING_LABELS: Record<keyof Tuning, string> = {
  text_scale: "Wielkość nagłówków grafik",
  headline_case: "Nagłówki grafik",
  shade: "Przyciemnienie tła i krycie pola",
  caption_scale: "Wielkość napisów w rolkach",
  caption_case: "Napisy w rolkach",
  motion_speed: "Tempo animacji grafik",
  screen_text: "Tekst na ekranie scen rolki",
  punch_cuts: "Cięcia z przybliżeniem w dłuższych scenach",
};
const CASES: Record<TextCase, string> = { auto: "jak w stylu", upper: "WERSALIKI", normal: "zwykła pisownia" };
const DEFAULT_TUNING: Tuning = {
  text_scale: 1, headline_case: "auto", shade: 1, caption_scale: 1, caption_case: "auto", motion_speed: 1,
  screen_text: true, punch_cuts: true,
};

function tuningSummary(tuning: Tuning): string[] {
  return (Object.keys(tuning) as (keyof Tuning)[])
    .filter((key) => tuning[key] !== DEFAULT_TUNING[key])
    .map((key) => {
      const value = tuning[key];
      const shown = typeof value === "boolean" ? (value ? "tak" : "nie")
        : typeof value === "number" ? `${Math.round(value * 100)}%` : CASES[value];
      return `${TUNING_LABELS[key]}: ${shown}`;
    });
}

function DesignProposalPanel({ brandId, branding, onChange }: ChoiceProps) {
  const [proposal, setProposal] = useState<DesignProposal | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card design-proposal">
      <div className="section-head">
        <div>
          <h2>Styl dopasowany do marki</h2>
          <p className="muted">
            Grafik zaproponuje układ grafik, napisy, animację i dostrojenie na podstawie Brand DNA, kolorów i opisu
            stylu. Nic się nie zmieni, dopóki nie zatwierdzisz. Kilka centów za propozycję.
          </p>
        </div>
        {!proposal && (
          <Button variant="secondary" disabled={busy} onClick={() => run(async () => setProposal(await api.proposeDesign(brandId)))}>
            {busy ? "Grafik myśli…" : "Zaproponuj styl"}
          </Button>
        )}
      </div>
      {proposal && (
        <>
          <ul className="proposal-list">
            <li><strong>Układ grafik:</strong> {labelOf(branding.graphic_layouts, proposal.graphic_layout)}</li>
            <li><strong>Napisy w rolkach:</strong> {labelOf(branding.caption_styles, proposal.caption_style)}</li>
            <li><strong>Animacja grafik:</strong> {labelOf(branding.motion_styles, proposal.motion_style)}</li>
            {tuningSummary(proposal.tuning).map((line) => <li key={line}>{line}</li>)}
          </ul>
          <p>{proposal.reason} <span className="muted">({proposal.model})</span></p>
          <div className="row">
            <Button disabled={busy} onClick={() => run(async () => {
              const { graphic_layout, caption_style, motion_style, tuning } = proposal;
              onChange(await api.saveDesign(brandId, { graphic_layout, caption_style, motion_style, tuning }));
              setProposal(null);
            })}>Zastosuj</Button>
            <Button variant="quiet" onClick={() => setProposal(null)}>Odrzuć</Button>
          </div>
        </>
      )}
      {error && <ErrorNotice message={error} />}
    </section>
  );
}

function TuningForm({ brandId, tuning, onChange }: { brandId: string; tuning: Tuning; onChange: (b: Branding) => void }) {
  const [draft, setDraft] = useState(tuning);
  const [error, setError] = useState("");
  const changed = JSON.stringify(draft) !== JSON.stringify(tuning);
  const set = (change: Partial<Tuning>) => setDraft({ ...draft, ...change });

  async function save(value: Tuning) {
    setError("");
    try {
      onChange(await api.saveTuning(brandId, value));
    } catch (e) {
      setError((e as Error).message);
    }
  }

  const slider = (key: "text_scale" | "shade" | "caption_scale" | "motion_speed", min: number, max: number) => (
    <label className="field tuning-slider">
      <span className="field-label">{TUNING_LABELS[key]}: {Math.round(draft[key] * 100)}%</span>
      <input type="range" min={min} max={max} step={0.05} value={draft[key]}
        onChange={(e) => set({ [key]: Number(e.target.value) })} />
    </label>
  );
  const caseSelect = (key: "headline_case" | "caption_case") => (
    <label className="field">
      <span className="field-label">{TUNING_LABELS[key]}</span>
      <select value={draft[key]} onChange={(e) => set({ [key]: e.target.value as TextCase })}>
        {(Object.keys(CASES) as TextCase[]).map((value) => <option key={value} value={value}>{CASES[value]}</option>)}
      </select>
    </label>
  );

  return (
    <section className="card tuning">
      <h2>Dostrojenie stylu</h2>
      <p className="muted">
        Drobne zmiany wybranych stylów, wspólne dla wszystkich materiałów marki. Podglądy powyżej pokazują efekt
        po zapisaniu. W gotowych materiałach: „Zastosuj układ marki”, „Zmontuj ponownie” albo „Animuj ponownie”.
      </p>
      <div className="tuning-grid">
        {slider("text_scale", 0.8, 1.3)}
        {caseSelect("headline_case")}
        {slider("shade", 0.5, 1.4)}
        {slider("caption_scale", 0.8, 1.3)}
        {caseSelect("caption_case")}
        {slider("motion_speed", 0.6, 1.6)}
      </div>
      <div className="tuning-toggles">
        {(["screen_text", "punch_cuts"] as const).map((key) => (
          <label key={key} className="checkbox">
            <input type="checkbox" checked={draft[key]} onChange={(e) => set({ [key]: e.target.checked })} />
            {TUNING_LABELS[key]}
          </label>
        ))}
        <p className="field-hint">
          Tekst na ekranie: hasło każdej sceny u góry kadru, a w pierwszej scenie większy hak z akcentem marki.
          Cięcia: sceny dłuższe niż ok. 2,5 s co ok. 1,8 s przeskakują na przybliżony kadr, bez nowych klipów.
        </p>
      </div>
      <div className="row">
        <Button disabled={!changed} onClick={() => save(draft)}>Zapisz dostrojenie</Button>
        <Button variant="quiet" onClick={() => { setDraft(DEFAULT_TUNING); save(DEFAULT_TUNING); }}>Przywróć domyślne</Button>
      </div>
      {error && <ErrorNotice message={error} />}
    </section>
  );
}

const VOICE_SLIDERS: { key: "stability" | "style" | "speed" | "similarity_boost"; label: string; hint: string;
  min: number; max: number }[] = [
  { key: "stability", label: "Stabilność", hint: "mniej: więcej emocji, więcej: równiej", min: 0, max: 1 },
  { key: "style", label: "Ekspresja", hint: "podkreślenie charakteru głosu", min: 0, max: 1 },
  { key: "speed", label: "Tempo", hint: "0,7–1,2 × naturalne tempo", min: 0.7, max: 1.2 },
  { key: "similarity_boost", label: "Wierność głosowi", hint: "jak blisko oryginalnego głosu", min: 0, max: 1 },
];

function VoiceSettingsForm({ brandId, voice, onChange }: {
  brandId: string; voice: Branding["voice"]; onChange: (b: Branding) => void;
}) {
  const [draft, setDraft] = useState(voice.settings);
  const [sample, setSample] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const changed = JSON.stringify(draft) !== JSON.stringify(voice.settings);
  const preset = voice.presets.find((p) => JSON.stringify(p.settings) === JSON.stringify(draft));

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card voice-settings">
      <h3>Charakter lektora</h3>
      <div className="row">
        {voice.presets.map((p) => (
          <button key={p.key} type="button" title={p.description} aria-pressed={preset?.key === p.key}
            className={`chip${preset?.key === p.key ? " chip-on" : ""}`} onClick={() => setDraft(p.settings)}>
            {p.label}
          </button>
        ))}
      </div>
      <p className="muted">{preset ? preset.description : "Własne ustawienia."}</p>
      <div className="tuning-grid">
        {VOICE_SLIDERS.map((slider) => (
          <label key={slider.key} className="field tuning-slider">
            <span className="field-label">{slider.label}: {draft[slider.key].toFixed(2).replace(".", ",")}</span>
            <input type="range" min={slider.min} max={slider.max} step={0.01} value={draft[slider.key]}
              onChange={(e) => setDraft({ ...draft, [slider.key]: Number(e.target.value) })} />
            <span className="field-hint">{slider.hint}</span>
          </label>
        ))}
      </div>
      <label className="checkbox">
        <input type="checkbox" checked={draft.use_speaker_boost}
          onChange={(e) => setDraft({ ...draft, use_speaker_boost: e.target.checked })} />
        Wzmocnienie podobieństwa do mówcy
      </label>
      <div className="row">
        <Button variant="secondary" disabled={busy} onClick={() => run(async () => {
          if (sample) URL.revokeObjectURL(sample);
          setSample(await api.voicePreview(brandId, draft));
        })}>{busy ? "Nagrywam…" : "Odsłuchaj próbkę"}</Button>
        <Button disabled={!changed || busy} onClick={() => run(async () => onChange(await api.saveVoiceSettings(brandId, draft)))}>
          Zapisz ustawienia lektora
        </Button>
      </div>
      {sample && <audio controls autoPlay src={sample} />}
      <p className="field-hint">
        Próbka to jedno zdanie (kilkadziesiąt znaków lektora ElevenLabs, ułamek centa). Ustawienia działają przy
        następnym nagraniu: w gotowej rolce kliknij „Nowy lektor”.
      </p>
      {error && <ErrorNotice message={error} />}
    </div>
  );
}

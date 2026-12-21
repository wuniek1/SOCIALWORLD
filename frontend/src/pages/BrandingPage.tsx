import { useRef, useState, type FormEvent } from "react";
import { useOutletContext } from "react-router-dom";
import { api } from "../api";
import { ColorsEditor } from "../components/BrandSections";
import type { BrandContext } from "../components/Layout";
import { Button, ErrorNotice, Loading, PageHeader } from "../components/ui";
import { useLoad } from "../useLoad";
import type { Branding, FontRole, LogoKind, StyleOption, Voice } from "../types";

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
      <GraphicLayouts brandId={brand.id} branding={data} onChange={setData} />
      <MotionStyles brandId={brand.id} branding={data} onChange={setData} />
      <CaptionStyles brandId={brand.id} branding={data} onChange={setData} />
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
    ...branding.logos.map((l) => String(l.present))].join("|");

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

import { useState, type FormEvent, type ReactNode } from "react";
import { Link, useOutletContext, useSearchParams } from "react-router-dom";
import { api } from "../api";
import { nameOf, useCatalog } from "../catalog";
import {
  AudienceSection, BasicsSection, ChannelsSection, VoiceSection, applyChange, missingFor, type BrandChange,
} from "../components/BrandSections";
import { Icon } from "../components/Icon";
import type { BrandContext } from "../components/Layout";
import { PlatformMark } from "../components/PlatformMark";
import { Button, ErrorNotice, IconButton, PageHeader, Popover, Sections, Toggle } from "../components/ui";
import type { Brand, BrandInput } from "../types";

type EditKey = "basics" | "audience" | "voice" | "channels";
const EDIT_SECTIONS = [
  { key: "basics", name: "Podstawy", Section: BasicsSection },
  { key: "audience", name: "Odbiorcy i rynek", Section: AudienceSection },
  { key: "voice", name: "Głos marki", Section: VoiceSection },
  { key: "channels", name: "Co i gdzie", Section: ChannelsSection },
] satisfies { key: EditKey; name: string; Section: unknown }[];

function inputOf(brand: Brand): BrandInput {
  const { id: _id, progress: _progress, ...input } = brand;
  return input;
}

export function BrandPage() {
  const { brand, reload } = useOutletContext<BrandContext>();
  const [params] = useSearchParams();
  const [editing, setEditing] = useState<EditKey | null>(null);

  return (
    <>
      {params.get("nowa") && (
        <p className="notice notice-ok">
          Marka gotowa, a zespół startowy czeka. Następny krok to <Link to="../analiza">Virtual Hunter</Link>: znajdź
          konkurencję i miej ją na oku. Swoje konta dodasz lub uzupełnisz w <Link to="../konta">Moich kontach</Link>.
        </p>
      )}
      {editing
        ? <BrandEditor brand={brand} start={editing} onDone={async () => { await reload(); setEditing(null); }} onCancel={() => setEditing(null)} />
        : <BrandSummary brand={brand} onEdit={setEditing} />}
    </>
  );
}

function BrandSummary({ brand, onEdit }: { brand: Brand; onEdit: (section: EditKey) => void }) {
  const catalog = useCatalog();
  const card = (section: EditKey, title: string, body: ReactNode, className = "") => (
    <section className={`card dna-card ${className}`}>
      <header><h2>{title}</h2><IconButton icon="studio" label={`Edytuj: ${title}`} onClick={() => onEdit(section)} /></header>
      {body}
    </section>
  );

  return (
    <>
      <PageHeader kicker="01 · Marka" title="Brand Compass" lead="Brand DNA: to, co każdy agent wie o marce."
        meta={<BrandBackup brandId={brand.id} />}
        action={<Button variant="secondary" onClick={() => onEdit("basics")}>Edytuj</Button>} />
      <div className="dna">
        {card("basics", brand.name, <LongText text={brand.niche} />, "dna-half")}
        {card("audience", "Do kogo mówisz", <LongText text={brand.audience || "Jeszcze nic. Dodaj odbiorców."} />, "dna-half")}
        {card("audience", "Rynek i język", <p>{brand.market}, {nameOf(catalog.languages, brand.language)}</p>)}
        {card("voice", "Ton", <p>{nameOf(catalog.tones, brand.tone)}</p>)}
        <section className="card dna-card">
          <header><h2>Wygląd</h2><Link to="../branding" className="icon-button" aria-label="Otwórz Branding" title="Otwórz Branding"><Icon name="right" size={17} /></Link></header>
          <span className="swatches">
            {Object.entries(brand.colors).map(([key, color]) => <span key={key} className="swatch" style={{ background: color }} title={color} />)}
          </span>
        </section>
        {card("voice", "Tak mówimy", <Rules text={brand.voice_do} mark="✓" />, "dna-half")}
        {card("voice", "Tego unikamy", <Rules text={brand.voice_avoid} mark="✕" />, "dna-half")}
        {card("channels", "Tworzy", (
          <span className="chips">{brand.formats.map((key) => <span key={key} className="chip-static">{nameOf(catalog.formats, key)}</span>)}</span>
        ), "dna-half")}
        {card("channels", "Publikuje na", (
          <span className="chips">{brand.platforms.map((key) => <span key={key} className="platform-name"><PlatformMark platform={key} />{nameOf(catalog.platforms, key)}</span>)}</span>
        ), "dna-half")}
      </div>
    </>
  );
}

/** Dłuższy opis: cztery linijki i „Więcej”. */
function LongText({ text }: { text: string }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <p className={open ? "" : "clamp-4"}>{text}</p>
      {text.length > 260 && <button type="button" className="link-button" onClick={() => setOpen(!open)}>{open ? "Mniej" : "Więcej"}</button>}
    </>
  );
}

function Rules({ text, mark }: { text: string; mark: string }) {
  const rules = text.split("\n").map((line) => line.trim()).filter(Boolean);
  if (rules.length === 0) return <p className="muted">Jeszcze nic. Dodaj zasady w edycji.</p>;
  return <ul className="rules">{rules.map((rule) => <li key={rule}><span aria-hidden>{mark}</span>{rule}</li>)}</ul>;
}

function BrandBackup({ brandId }: { brandId: string }) {
  const [withMedia, setWithMedia] = useState(false);
  return (
    <Popover label={<><Icon name="download" size={15} /> Kopia marki <Icon name="down" size={14} /></>}>
      <p>
        ZIP z Brand DNA, brandingiem, zespołem, pamięcią, kontami i ustawieniami. Przeniesiesz go na inny komputer
        w <Link to="../przenies">Przenieś markę</Link>. Klucze API nie trafiają do pliku.
      </p>
      <div className="row spread">
        <span>Dołącz materiały z Produkcji</span>
        <Toggle checked={withMedia} onChange={setWithMedia} label="Dołącz materiały z Produkcji (plik może być duży)" />
      </div>
      <a className="button button-primary" href={api.exportUrl(brandId, withMedia)} download>Zapisz kopię marki</a>
    </Popover>
  );
}

function BrandEditor({ brand, start, onDone, onCancel }: {
  brand: Brand; start: EditKey; onDone: () => Promise<void>; onCancel: () => void;
}) {
  const [value, setValue] = useState(inputOf(brand));
  const [section, setSection] = useState<EditKey>(start);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const set = (change: BrandChange) => setValue((current) => applyChange(current, change));
  const { name, Section } = EDIT_SECTIONS.find((item) => item.key === section)!;

  async function save(event: FormEvent) {
    event.preventDefault();
    const incomplete = EDIT_SECTIONS.find(({ key }) => missingFor(key, value));
    if (incomplete) {
      setSection(incomplete.key);
      return setError(missingFor(incomplete.key, value));
    }
    setSaving(true);
    try {
      await api.updateBrand(brand.id, value);
      await onDone();
    } catch (e) {
      setError((e as Error).message);
      setSaving(false);
    }
  }

  return (
    <form onSubmit={save} noValidate>
      <PageHeader kicker="01 · Marka" title="Edycja Brand DNA" lead="Zmiany zasad głosu od razu trafią do pamięci marki." />
      <Sections label="Części Brand DNA" sections={EDIT_SECTIONS} value={section} onChange={setSection}>
        <section className="card">
          <h2>{name}</h2>
          <Section value={value} set={set} />
        </section>
        {error && <ErrorNotice message={error} />}
        <div className="sticky-actions">
          <Button type="button" variant="secondary" onClick={onCancel}>Anuluj</Button>
          <Button type="submit" disabled={saving}>{saving ? "Zapisuję…" : "Zapisz zmiany"}</Button>
        </div>
      </Sections>
    </form>
  );
}

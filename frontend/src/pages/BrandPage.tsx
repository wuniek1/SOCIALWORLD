import { useState, type FormEvent } from "react";
import { Link, useOutletContext, useSearchParams } from "react-router-dom";
import { api } from "../api";
import { nameOf, useCatalog } from "../catalog";
import {
  AudienceSection, BasicsSection, ChannelsSection, VoiceSection, applyChange, missingFor, type BrandChange,
} from "../components/BrandSections";
import type { BrandContext } from "../components/Layout";
import { Button, ErrorNotice, PageHeader, Toggle } from "../components/ui";
import type { Brand, BrandInput } from "../types";

function inputOf(brand: Brand): BrandInput {
  const { id: _id, progress: _progress, ...input } = brand;
  return input;
}

export function BrandPage() {
  const { brand, reload } = useOutletContext<BrandContext>();
  const [params] = useSearchParams();
  const [editing, setEditing] = useState(false);

  return (
    <>
      {params.get("nowa") && (
        <p className="notice notice-ok">
          Marka gotowa, a zespół startowy czeka. Następny krok to <Link to="../analiza">Virtual Hunter</Link>: znajdź
          konkurencję i miej ją na oku. Swoje konta dodasz lub uzupełnisz w <Link to="../konta">Moich kontach</Link>.
        </p>
      )}
      {editing
        ? <BrandEditor brand={brand} onDone={async () => { await reload(); setEditing(false); }} onCancel={() => setEditing(false)} />
        : <BrandSummary brand={brand} onEdit={() => setEditing(true)} />}
    </>
  );
}

function BrandSummary({ brand, onEdit }: { brand: Brand; onEdit: () => void }) {
  const catalog = useCatalog();
  const rows: [string, string][] = [
    ["Czym się zajmuje", brand.niche],
    ["Odbiorcy", brand.audience || "—"],
    ["Rynek i język", `${brand.market}, ${nameOf(catalog.languages, brand.language)}`],
    ["Ton", nameOf(catalog.tones, brand.tone)],
    ["Tworzy", brand.formats.map((key) => nameOf(catalog.formats, key)).join(", ")],
    ["Publikuje na", brand.platforms.map((key) => nameOf(catalog.platforms, key)).join(", ")],
  ];

  return (
    <>
      <PageHeader kicker="01 · Marka" title="Brand Compass" lead={`${brand.name}: Brand DNA, czyli to, co każdy agent wie o marce.`}
        action={<Button variant="secondary" onClick={onEdit}>Edytuj</Button>} />
      <div className="card">
        <dl className="facts">
          {rows.map(([label, text]) => (
            <div key={label}><dt>{label}</dt><dd>{text}</dd></div>
          ))}
          <div>
            <dt>Wygląd</dt>
            <dd className="swatches">
              {Object.entries(brand.colors).map(([key, color]) => (
                <span key={key} className="swatch" style={{ background: color }} title={color} />
              ))}
              <Link to="../branding">Kolory, logo i fonty w Brandingu</Link>
            </dd>
          </div>
        </dl>
      </div>
      <div className="split">
        <div className="card">
          <h2>Tak mówimy</h2>
          <p className="pre">{brand.voice_do || "Jeszcze nic. Dodaj zasady w edycji."}</p>
        </div>
        <div className="card">
          <h2>Tego unikamy</h2>
          <p className="pre">{brand.voice_avoid || "Jeszcze nic. Dodaj zasady w edycji."}</p>
        </div>
      </div>
      <BrandBackup brandId={brand.id} />
    </>
  );
}

function BrandBackup({ brandId }: { brandId: string }) {
  const [withMedia, setWithMedia] = useState(false);
  return (
    <section className="card">
      <h2>Kopia marki</h2>
      <p>
        Plik ZIP z Brand DNA, brandingiem, zespołem, pamięcią marki, kontami i ustawieniami. Przeniesiesz go na inny
        komputer w <Link to="/przenies">Przenieś markę</Link>. Klucze API nie trafiają do pliku.
      </p>
      <div className="row backup-row">
        <Toggle checked={withMedia} onChange={setWithMedia} label="Dołącz materiały z Produkcji" />
        <span>Dołącz materiały z Produkcji (plik może być duży)</span>
      </div>
      <a className="button button-secondary" href={api.exportUrl(brandId, withMedia)} download>Zapisz kopię marki</a>
    </section>
  );
}

const EDIT_SECTIONS = [
  { key: "basics", title: "Podstawy", Section: BasicsSection },
  { key: "audience", title: "Odbiorcy i rynek", Section: AudienceSection },
  { key: "voice", title: "Głos marki", Section: VoiceSection },
  { key: "channels", title: "Co i gdzie publikujesz", Section: ChannelsSection },
];

function BrandEditor({ brand, onDone, onCancel }: { brand: Brand; onDone: () => Promise<void>; onCancel: () => void }) {
  const [value, setValue] = useState(inputOf(brand));
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const set = (change: BrandChange) => setValue((current) => applyChange(current, change));

  async function save(event: FormEvent) {
    event.preventDefault();
    const missing = EDIT_SECTIONS.map(({ key }) => missingFor(key, value)).find(Boolean);
    if (missing) return setError(missing);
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
      <PageHeader title="Edycja Brand DNA" lead="Zmiany zasad głosu od razu trafią do pamięci marki." />
      {EDIT_SECTIONS.map(({ key, title, Section }) => (
        <section key={key} className="card">
          <h2>{title}</h2>
          <Section value={value} set={set} />
        </section>
      ))}
      {error && <ErrorNotice message={error} />}
      <div className="sticky-actions">
        <Button type="button" variant="secondary" onClick={onCancel}>Anuluj</Button>
        <Button type="submit" disabled={saving}>{saving ? "Zapisuję…" : "Zapisz zmiany"}</Button>
      </div>
    </form>
  );
}

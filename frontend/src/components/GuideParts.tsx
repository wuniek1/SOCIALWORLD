import type { ReactNode } from "react";
import { api } from "../api";
import { useCatalog } from "../catalog";
import type { BrandGuide, BrandInput, FontRole, GuideChoice, GuideColor, GuideFindings, GuideSource, GuideText, GuideTextKey, LogoKind } from "../types";
import { applyChange, ChannelsSection, ColorsEditor, type BrandChange } from "./BrandSections";
import { Badge, Button, ChoiceGrid, Drawer, Field } from "./ui";

export type Shown = { title: string; source: GuideSource };
type PartProps = {
  guide: BrandGuide; findings: GuideFindings; choice: GuideChoice; set: (change: Partial<GuideChoice>) => void; show: (shown: Shown) => void;
};

const shortName = (guide: BrandGuide, id: number | null) => guide.files.find((file) => file.id === id)?.name.split("/").pop() ?? "nieznany plik";

/** Źródło znaleziska: plik i strona do podejrzenia oraz ostrzeżenie, gdy Studio nie potwierdziło go w pliku. */
function Source({ guide, title, source, show }: { guide: BrandGuide; title: string; source: GuideSource; show: PartProps["show"] }) {
  const pages = guide.files.find((file) => file.id === source.file)?.pages ?? 1;
  return (
    <span className="guide-source">
      <button type="button" className="link-button" onClick={() => show({ title, source })}>
        {shortName(guide, source.file)}{pages > 1 ? `, s. ${source.page}` : ""}
      </button>
      {source.proof === "image" && <Badge>odczytane z obrazu</Badge>}
      {source.proof === "none" && <Badge tone="warn">niepotwierdzone, sprawdź</Badge>}
    </span>
  );
}

export function SourceDrawer({ guide, shown, onClose }: { guide: BrandGuide; shown: Shown; onClose: () => void }) {
  const { source, title } = shown;
  const file = guide.files.find((item) => item.id === source.file);
  const drawn = file && file.kind !== "text" && file.kind !== "font";
  return (
    <Drawer title={title} label="Źródło" wide onClose={onClose}
      kicker={`${shortName(guide, source.file)}${file?.pages && file.pages > 1 ? `, strona ${source.page}` : ""}`}>
      {source.quote && <blockquote className="guide-quote">{source.quote}</blockquote>}
      {source.proof === "none" && <p className="notice notice-warn">Nie znaleźliśmy tego w pliku. Claude mógł się pomylić, więc sprawdź, zanim użyjesz.</p>}
      {drawn && <img className="guide-page" src={api.guidePageUrl(guide.id, file.id, source.page)} alt={`Strona ${source.page} pliku ${file.name}`} />}
    </Drawer>
  );
}

/** Znaleziska pod polem: co mówią materiały, skąd to jest i przycisk, który wpisuje to do pola. */
function Evidence({ part, items, used, action, onUse, single }: {
  part: PartProps; items: GuideText[]; used: (value: string) => boolean; action: string; onUse: (value: string) => void; single?: boolean;
}) {
  if (!items.length) return <p className="field-hint guide-empty">Nie ma tego w materiałach. Uzupełnij albo zostaw puste.</p>;
  return (
    <ul className="guide-evidence">
      {items.map((item, index) => (
        <li key={index}>
          <span className="guide-value">
            {!(single && used(item.value)) && item.value}
            <Source guide={part.guide} title={item.value} source={item} show={part.show} />
          </span>
          {used(item.value) ? <span className="muted small">✓ wpisane</span>
            : <Button type="button" variant="quiet" onClick={() => onUse(item.value)}>{action}</Button>}
        </li>
      ))}
    </ul>
  );
}

const setBrand = ({ choice, set }: PartProps) => (change: BrandChange) => set({ brand: applyChange(choice.brand, change) });

/** Pole z jedną wartością: materiały mogą podawać kilka wersji, wybiera człowiek. */
function Single({ part, found, label, value, onChange, max, multiline }: {
  part: PartProps; found: GuideTextKey; label: string; value: string; onChange: (value: string) => void; max: number; multiline?: boolean;
}) {
  return (
    <div className="guide-field">
      <Field label={label} value={value} onChange={onChange} maxLength={max} multiline={multiline} />
      <Evidence part={part} items={part.findings[found]} action="Użyj" single used={(text) => text.slice(0, max) === value}
        onUse={(text) => onChange(text.slice(0, max))} />
    </div>
  );
}

/** Pole z listą zasad, każda w osobnej linii. */
function Lines({ part, found, label, value, onChange }: {
  part: PartProps; found: GuideTextKey; label: string; value: string; onChange: (value: string) => void;
}) {
  return (
    <div className="guide-field">
      <Field label={label} hint="Każda zasada w osobnej linii." multiline value={value} onChange={onChange} maxLength={1500} />
      <Evidence part={part} items={part.findings[found]} action="Dodaj" used={(text) => value.includes(text)}
        onUse={(text) => onChange(`${value}\n${text}`.trim().slice(0, 1500))} />
    </div>
  );
}

export function WordsPart(part: PartProps) {
  const { choice, set } = part;
  const change = setBrand(part);
  const text = (key: keyof BrandInput) => (value: string) => change({ [key]: value });
  return (
    <section className="card">
      <Single part={part} found="name" label="Nazwa marki" value={choice.brand.name} onChange={text("name")} max={60} />
      <Single part={part} found="niche" label="Czym zajmuje się marka?" value={choice.brand.niche} onChange={text("niche")} max={600} multiline />
      <Single part={part} found="audience" label="Do kogo mówi?" value={choice.brand.audience} onChange={text("audience")} max={300} />
      <Single part={part} found="tagline" label="Hasło" value={choice.tagline} onChange={(tagline) => set({ tagline })} max={200} />
    </section>
  );
}

export function VoicePart(part: PartProps) {
  const { choice, findings, guide, set, show } = part;
  const { tones } = useCatalog();
  const change = setBrand(part);
  const kept = new Set(choice.rules.map((rule) => rule.text));
  const toggle = (item: GuideText) => set({
    rules: kept.has(item.value) ? choice.rules.filter((rule) => rule.text !== item.value)
      : [...choice.rules, { text: item.value, source: `${shortName(guide, item.file)}, s. ${item.page}` }],
  });
  return (
    <>
      <section className="card">
        <h2>Zakazy i stałe zasady</h2>
        <p className="muted">Tych Załoga zawsze przestrzega. Opis i głos pomagają jej zrozumieć markę, ale nie są sztywną ramą.</p>
        {!findings.rules.length && <p className="field-hint">Nie ma ich w materiałach. Dodasz je później w Pamięci marki.</p>}
        <ul className="guide-evidence">
          {findings.rules.map((item, index) => (
            <li key={index}>
              <label className="check guide-value">
                <input type="checkbox" checked={kept.has(item.value)} onChange={() => toggle(item)} />
                <span>{item.value}</span>
              </label>
              <Source guide={guide} title={item.value} source={item} show={show} />
            </li>
          ))}
        </ul>
      </section>
      <section className="card">
        <p className="field-label">Jak brzmi marka?</p>
        {!findings.tone && <p className="field-hint">Materiały nie mówią tego wprost. Wybierz najbliższy ton.</p>}
        <ChoiceGrid options={tones} selected={[choice.brand.tone]} multiple={false} onToggle={(tone) => change({ tone })} />
        <Lines part={part} found="voice_do" label="Tak mówimy" value={choice.brand.voice_do} onChange={(voice_do) => change({ voice_do })} />
        <Lines part={part} found="voice_avoid" label="Tego unikamy" value={choice.brand.voice_avoid} onChange={(voice_avoid) => change({ voice_avoid })} />
      </section>
    </>
  );
}

const ROLES = { primary: "Główny", secondary: "Tło", accent: "Akcent", extra: "Dodatkowy", skip: "Pomiń" } as const;
type Role = keyof typeof ROLES;

export function ColorsPart(part: PartProps) {
  const { choice, findings, guide, set, show } = part;
  const { colors } = choice.brand;
  const roleOf = ({ hex }: GuideColor): Role => (Object.keys(colors) as Role[]).find((key) => colors[key] === hex)
    ?? (choice.extra_colors.some((color) => color.hex === hex) ? "extra" : "skip");

  function assign({ hex, name, use }: GuideColor, role: Role) {
    const next = Object.fromEntries(Object.entries(colors).filter(([key, value]) => value !== hex && key !== role));
    const freed = findings.colors.filter((color) => color.hex !== hex && colors[role] === color.hex);  // ustępuje miejsca, ale nie znika
    const extra = choice.extra_colors.filter((color) => color.hex !== hex).concat(freed.map((color) => ({ hex: color.hex, name: color.name, use: color.use })));
    if (role === "extra") extra.push({ hex, name, use });
    else if (role !== "skip") next[role] = hex;
    set({ brand: { ...choice.brand, colors: next }, extra_colors: extra });
  }

  return (
    <section className="card">
      <p className="muted">Główny, tło i akcent trafiają do grafik i napisów. Dodatkowe zapiszemy w stylu wizualnym marki.</p>
      <ColorsEditor colors={colors} onChange={(key, color) => set({ brand: { ...choice.brand, colors: { ...colors, [key]: color.toUpperCase() } } })} />
      {!findings.colors.length && <p className="field-hint">W materiałach nie ma palety. Ustaw kolory albo zostaw je na później.</p>}
      <ul className="guide-evidence">
        {findings.colors.map((color) => (
          <li key={color.hex}>
            <span className="guide-swatch" style={{ background: color.hex }} aria-hidden />
            <span className="guide-value">
              <strong>{color.name || color.hex}</strong> <code>{color.hex}</code>{color.use && <span className="muted"> {color.use}</span>}
              <Source guide={guide} title={`${color.name} ${color.hex}`.trim()} source={color} show={show} />
            </span>
            <select className="select-small" aria-label={`Rola koloru ${color.name || color.hex}`} value={roleOf(color)}
              onChange={(e) => assign(color, e.target.value as Role)}>
              {Object.entries(ROLES).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
            </select>
          </li>
        ))}
      </ul>
    </section>
  );
}

const FONT_ROLES: [FontRole, string][] = [["heading", "Nagłówki"], ["body", "Tekst"]];

export function FontsPart({ guide, findings, choice, set, show }: PartProps) {
  const { fonts } = useCatalog();
  const files = guide.files.filter((file) => file.kind === "font");
  const known = (name: string) => files.some((file) => file.family?.startsWith(name)) || fonts.includes(name);
  const missing = findings.fonts.filter((font) => !known(font.name));

  function pick(role: FontRole, value: string) {
    const file = files.find((item) => `plik-${item.id}` === value);
    set({ [role]: file ? { name: file.family, file: file.id } : { name: value, file: null } });
  }

  return (
    <section className="card">
      <div className="font-grid">
        {FONT_ROLES.map(([role, label]) => (
          <label key={role} className="field">
            <span className="field-label">{label}</span>
            <select value={choice[role].file ? `plik-${choice[role].file}` : choice[role].name} onChange={(e) => pick(role, e.target.value)}>
              <option value="">Nie wybrano</option>
              {files.length > 0 && (
                <optgroup label="Pliki z materiałów">
                  {files.map((file) => <option key={file.id} value={`plik-${file.id}`}>{file.family} {file.style}</option>)}
                </optgroup>
              )}
              <optgroup label="Lista Studia">{fonts.map((name) => <option key={name}>{name}</option>)}</optgroup>
            </select>
          </label>
        ))}
      </div>
      {!findings.fonts.length && <p className="field-hint">Materiały nie mówią, jakich fontów używa marka.</p>}
      <ul className="guide-evidence">
        {findings.fonts.map((font, index) => (
          <li key={index}>
            <span className="guide-value"><strong>{font.name}</strong>{font.use && <span className="muted"> {font.use}</span>}
              <Source guide={guide} title={font.name} source={font} show={show} /></span>
          </li>
        ))}
      </ul>
      {missing.length > 0 && <p className="notice notice-warn">Nie mamy pliku: {missing.map((font) => font.name).join(", ")}. Po utworzeniu marki
        wgraj go w Brandingu (TTF albo OTF) albo wybierz teraz podobny font z listy.</p>}
      {(choice.heading.file || choice.body.file) && <p className="notice notice-info">Używasz fontu z pliku. Upewnij się, że licencja
        pozwala używać go w grafikach i filmach. Część licencji obejmuje tylko stronę albo tylko druk.</p>}
    </section>
  );
}

const LOGO_SLOTS: [LogoKind, string][] = [["main", "Logo główne, na jasne tło"], ["dark", "Logo na ciemne tło"], ["icon", "Sygnet (ikona)"]];

export function LogoPart({ guide, findings, choice, set, show }: PartProps) {
  const photos = guide.files.filter((file) => file.kind === "image" && findings.style_images.includes(file.id));
  const toggle = (id: number) => set({
    style_images: choice.style_images.includes(id) ? choice.style_images.filter((item) => item !== id) : [...choice.style_images, id],
  });
  return (
    <>
      {LOGO_SLOTS.map(([slot, label]) => (
        <section key={slot} className="card">
          <h2>{label}</h2>
          {!findings.logos.length && <p className="field-hint">Nie znaleźliśmy logo. Wgrasz je w Brandingu.</p>}
          {findings.logos.length > 0 && (
            <div className="logo-options" role="group" aria-label={label}>
              {findings.logos.map((logo) => {
                const on = choice.logos[slot] === logo.id;
                return (
                  <button key={logo.id} type="button" aria-pressed={on} className={`style-choice logo-option${on ? " style-choice-on" : ""}`}
                    onClick={() => set({ logos: { ...choice.logos, [slot]: on ? undefined : logo.id } })}>
                    <span className={`logo-option-picture${slot === "dark" || logo.light ? " logo-preview-dark" : ""}`}>
                      <img src={api.guideLogoUrl(guide.id, logo.id)} alt="" />
                    </span>
                    <strong>{logo.label || `Wersja ${logo.id}`}</strong>
                    <small>{logo.cut ? `wycięte ze strony ${logo.page}` : shortName(guide, logo.file)}</small>
                  </button>
                );
              })}
            </div>
          )}
        </section>
      ))}
      {findings.logos.some((logo) => logo.cut) && <p className="notice notice-info">Logo wycięte z księgi marki ma do 1600 px. Jeśli masz
        osobny plik SVG albo PNG, wgraj go później w Brandingu.</p>}
      <section className="card">
        <h2>Styl zdjęć i grafik</h2>
        <Lines part={{ guide, findings, choice, set, show }} found="style" label="Jak wyglądają obrazy marki" value={choice.style_note}
          onChange={(style_note) => set({ style_note })} />
        {photos.length > 0 && (
          <>
            <p className="field-label">Wzorce stylu dla nowych obrazów</p>
            <div className="logo-options">
              {photos.map((file) => {
                const on = choice.style_images.includes(file.id);
                return (
                  <button key={file.id} type="button" aria-pressed={on} className={`style-choice logo-option${on ? " style-choice-on" : ""}`}
                    onClick={() => toggle(file.id)}>
                    <span className="logo-option-picture"><img src={api.guidePageUrl(guide.id, file.id, 1)} alt="" /></span>
                    <small>{shortName(guide, file.id)}</small>
                  </button>
                );
              })}
            </div>
          </>
        )}
      </section>
    </>
  );
}

export function ChannelsPart(part: PartProps): ReactNode {
  const { languages } = useCatalog();
  const { choice, findings } = part;
  const change = setBrand(part);
  return (
    <section className="card">
      <p className="muted">Tego zwykle nie ma w księdze marki, więc wybierasz sam.</p>
      <ChannelsSection value={choice.brand} set={change} />
      {findings.market.length > 0
        ? <Single part={part} found="market" label="Rynek" value={choice.brand.market} onChange={(market) => change({ market })} max={80} />
        : <Field label="Rynek" value={choice.brand.market} onChange={(market) => change({ market })} maxLength={80} />}
      <p className="field-label">Język publikacji{findings.language ? " (z materiałów)" : ""}</p>
      <ChoiceGrid options={languages} selected={[choice.brand.language]} multiple={false} onToggle={(language) => change({ language })} />
    </section>
  );
}

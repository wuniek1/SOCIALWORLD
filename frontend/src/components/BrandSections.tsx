import { useCatalog } from "../catalog";
import type { BrandInput } from "../types";
import { ChoiceGrid, Field } from "./ui";

export type BrandChange = Partial<BrandInput> | ((current: BrandInput) => Partial<BrandInput>);
export type SectionProps = { value: BrandInput; set: (change: BrandChange) => void };

export const applyChange = (current: BrandInput, change: BrandChange): BrandInput => ({
  ...current,
  ...(typeof change === "function" ? change(current) : change),
});

export const EMPTY_BRAND: BrandInput = {
  name: "",
  niche: "",
  audience: "",
  market: "Polska",
  language: "pl",
  tone: "warm",
  voice_do: "",
  voice_avoid: "",
  colors: { primary: "#1f3a5f", secondary: "#f4efe6", accent: "#e0a84b" },
  platforms: [],
  formats: [],
};

const toggled = (list: string[], key: string) =>
  list.includes(key) ? list.filter((item) => item !== key) : [...list, key];

export function BasicsSection({ value, set }: SectionProps) {
  return (
    <>
      <Field label="Nazwa marki" value={value.name} onChange={(name) => set({ name })}
        placeholder="np. Pracownia Północ" maxLength={60} autoFocus />
      <Field label="Czym zajmuje się marka?" multiline value={value.niche} onChange={(niche) => set({ niche })}
        hint="Dwa, trzy zdania: co oferujesz i o czym chcesz mówić."
        placeholder="np. Palarnia kawy speciality. Uczymy parzyć kawę w domu i pokazujemy nowe ziarna."
        maxLength={600} />
    </>
  );
}

export function AudienceSection({ value, set }: SectionProps) {
  const { languages } = useCatalog();
  return (
    <>
      <Field label="Do kogo mówisz?" value={value.audience} onChange={(audience) => set({ audience })}
        placeholder="np. Miłośnicy kawy, 25–45 lat, pracujący z domu" maxLength={300} />
      <Field label="Rynek" value={value.market} onChange={(market) => set({ market })}
        placeholder="np. Polska" maxLength={80} />
      <p className="field-label">Język publikacji</p>
      <ChoiceGrid options={languages} selected={[value.language]} multiple={false}
        onToggle={(language) => set({ language })} />
    </>
  );
}

export function VoiceSection({ value, set }: SectionProps) {
  const { tones } = useCatalog();
  return (
    <>
      <p className="field-label">Jak brzmi marka?</p>
      <ChoiceGrid options={tones} selected={[value.tone]} multiple={false} onToggle={(tone) => set({ tone })} />
      <Field label="Tak mówimy" multiline value={value.voice_do} onChange={(voice_do) => set({ voice_do })}
        hint="Każda zasada w osobnej linii. Trafią do pamięci marki."
        placeholder={"Mówimy na Ty\nKrótkie zdania\nKonkretne przykłady"} maxLength={1500} />
      <Field label="Tego unikamy" multiline value={value.voice_avoid} onChange={(voice_avoid) => set({ voice_avoid })}
        placeholder={"Żargon branżowy\nObietnice bez pokrycia"} maxLength={1500} />
    </>
  );
}

const COLOR_LABELS: Record<string, string> = { primary: "Główny", secondary: "Tło", accent: "Akcent" };

type ColorsProps = { colors: Record<string, string>; onChange: (key: string, color: string) => void };

export function ColorsEditor({ colors, onChange }: ColorsProps) {
  return (
    <div className="colors">
      {Object.entries(COLOR_LABELS).map(([key, label]) => (
        <label key={key} className="color-field">
          <input type="color" value={colors[key] ?? "#ffffff"} onChange={(e) => onChange(key, e.target.value)} />
          <span className="field-label">{label}</span>
          <code>{colors[key]}</code>
        </label>
      ))}
    </div>
  );
}

export function LookSection({ value, set }: SectionProps) {
  return (
    <>
      <p className="field-hint">Kolory trafią do grafik, miniatur i napisów. Logo i fonty dodasz później w Brandingu.</p>
      <ColorsEditor colors={value.colors}
        onChange={(key, color) => set((current) => ({ colors: { ...current.colors, [key]: color } }))} />
    </>
  );
}

export function ChannelsSection({ value, set }: SectionProps) {
  const { formats, platforms } = useCatalog();
  return (
    <>
      <p className="field-label">Co chcesz tworzyć?</p>
      <ChoiceGrid options={formats} selected={value.formats}
        onToggle={(key) => set((current) => ({ formats: toggled(current.formats, key) }))} />
      <p className="field-label">Gdzie publikujesz?</p>
      <ChoiceGrid options={platforms} selected={value.platforms}
        onToggle={(key) => set((current) => ({ platforms: toggled(current.platforms, key) }))} />
    </>
  );
}

export function missingFor(section: string, value: BrandInput): string {
  if (section === "basics" && !value.name.trim()) return "Wpisz nazwę marki.";
  if (section === "basics" && value.niche.trim().length < 3) return "Opisz w kilku słowach, czym zajmuje się marka.";
  if (section === "channels" && value.formats.length === 0) return "Wybierz co najmniej jeden rodzaj treści.";
  if (section === "channels" && value.platforms.length === 0) return "Wybierz co najmniej jedną platformę.";
  return "";
}

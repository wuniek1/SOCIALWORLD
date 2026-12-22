import { useState } from "react";
import { api } from "../api";
import { nameOf, useCatalog } from "../catalog";
import { fontFamily } from "../fonts";
import type { BrandChoice, BrandDraft, Crew, Direction } from "../types";
import {
  AudienceSection, BasicsSection, ChannelsSection, ColorsEditor, VoiceSection, applyChange, type BrandChange,
} from "./BrandSections";
import { Button, ChoiceGrid, Field, Tabs } from "./ui";

export type StepProps = {
  draft: BrandDraft;
  choice: BrandChoice;
  set: (change: Partial<BrandChoice>) => void;
  busy: boolean;
};

type Palette = { primary?: string; secondary?: string; accent?: string };

/** Przykładowa grafika w stylu marki, złożona przez Studio (bez kosztów). */
function LookPreview({ colors, font, layout, headline }: { colors: Palette; font: string; layout: string; headline: string }) {
  const { primary = "#1b1b18", secondary = "#ffffff", accent = "#ffb300" } = colors;
  const src = api.lookPreviewUrl({ primary, secondary, accent, font, layout, headline });
  return <img className="look-preview" src={src} width={540} height={675} alt={`Przykładowa grafika: ${headline}`} />;
}

function Swatches({ colors }: { colors: string[] }) {
  return <span className="swatches">{colors.map((color) => <span key={color} className="swatch" style={{ background: color }} title={color} />)}</span>;
}

export function DirectionStep({ draft, chosen, onChoose }: {
  draft: BrandDraft; chosen: number | null; onChoose: (index: number, direction: Direction) => void;
}) {
  const { tones } = useCatalog();
  const { directions, trends } = draft.proposals ?? { directions: [], trends: [] };
  const picked = chosen === null ? undefined : directions[chosen];
  return (
    <>
      <div className="directions" role="radiogroup" aria-label="Kierunki marki">
        {directions.map((direction, index) => (
          <button key={direction.title} type="button" role="radio" aria-checked={index === chosen}
            className={`style-choice direction${index === chosen ? " style-choice-on" : ""}`} onClick={() => onChoose(index, direction)}>
            <LookPreview colors={direction} font={direction.heading_font} layout={direction.graphic_layout} headline={direction.headline} />
            <strong className="direction-title">{direction.title}{index === chosen && " ✓"}</strong>
            <span>{direction.idea}</span>
            <span className="direction-look">
              <Swatches colors={[direction.primary, direction.secondary, direction.accent]} />
              <span style={{ fontFamily: fontFamily(direction.heading_font, "heading") }}>{direction.heading_font}</span>
            </span>
          </button>
        ))}
      </div>
      {picked && (
        <section className="card direction-details">
          <p className="tagline" style={{ fontFamily: fontFamily(picked.heading_font, "heading") }}>{picked.tagline}</p>
          <p>{picked.why}</p>
          <p className="muted">Ton: {nameOf(tones, picked.tone)}. {picked.voice_do.slice(0, 3).join(" · ")}</p>
        </section>
      )}
      {draft.researched ? trends.length > 0 && (
        <details className="fold">
          <summary><strong>Na czym się opieramy</strong><span className="muted">{trends.length} {trends.length === 1 ? "źródło" : "wniosków ze źródłami"}</span></summary>
          <ul>{trends.map((trend) => (
            <li key={trend.text}>{trend.text} <a href={trend.url} target="_blank" rel="noreferrer">{new URL(trend.url).hostname}</a></li>
          ))}</ul>
        </details>
      ) : <p className="notice notice-info">Wyszukiwanie w sieci nie zadziałało, więc te propozycje nie uwzględniają bieżących trendów.</p>}
    </>
  );
}

export function NameStep({ draft, choice, set, busy, onMore }: StepProps & { onMore: () => void }) {
  const names = draft.proposals?.names ?? [];
  const { brand } = choice;
  const setName = (name: string) => set({ brand: { ...brand, name } });
  const handle = brand.name.toLowerCase().normalize("NFD").replace(/ł/g, "l").replace(/[^a-z0-9]/g, "");
  return (
    <>
      <section className="card">
        <Field label="Nazwa marki" value={brand.name} onChange={setName} maxLength={60}
          placeholder={names.length ? "Wybierz z listy albo wpisz własną" : "Wpisz nazwę"} />
        {brand.name.trim() && <p className="wordmark" style={{ fontFamily: fontFamily(choice.heading_font, "heading") }}>{brand.name}</p>}
        <label className="checkbox">
          <input type="checkbox" checked={choice.wordmark} onChange={(e) => set({ wordmark: e.target.checked })} />
          Użyj tego napisu jako logo na start (bez kosztów, zmienisz je w Brandingu)
        </label>
      </section>
      {names.length > 0 && (
        <div className="names" role="radiogroup" aria-label="Propozycje nazw">
          {names.map((idea) => (
            <button key={idea.name} type="button" role="radio" aria-checked={idea.name === brand.name}
              className={`style-choice${idea.name === brand.name ? " style-choice-on" : ""}`} onClick={() => setName(idea.name)}>
              <strong className="name-idea" style={{ fontFamily: fontFamily(choice.heading_font, "heading") }}>{idea.name}</strong>
              <span className="muted small">{idea.why}</span>
            </button>
          ))}
        </div>
      )}
      <Button type="button" variant="secondary" disabled={busy} onClick={onMore}>
        {busy ? "Szukam nazw…" : names.length ? "Pokaż inne nazwy" : "Zaproponuj nazwy"}
      </Button>
      <div className="notice notice-warn name-check">
        <p><strong>Sprawdź nazwę, zanim ją ogłosisz.</strong> Studio nie wie, czy jest wolna. Zobacz{" "}
          <a href="https://www.dns.pl/whois" target="_blank" rel="noreferrer">domenę .pl</a>,{" "}
          <a href={`https://www.instagram.com/${handle}`} target="_blank" rel="noreferrer">konto na Instagramie</a> i{" "}
          <a href="https://www.tmdn.org/tmview/" target="_blank" rel="noreferrer">znaki towarowe (TMview)</a>.</p>
      </div>
    </>
  );
}

type WordsTab = "basics" | "audience" | "voice" | "channels";

export function WordsStep({ draft, choice, set }: StepProps) {
  const [tab, setTab] = useState<WordsTab>("basics");
  const props = {
    value: choice.brand,
    set: (change: BrandChange) => set({ brand: applyChange(choice.brand, change) }),
  };
  return (
    <>
      <Tabs label="Części opisu marki" value={tab} onChange={setTab}
        tabs={[["basics", "Opis"], ["audience", "Odbiorcy"], ["voice", "Głos"], ["channels", "Co i gdzie"]]} />
      <section className="card">
        {tab === "basics" && (
          <>
            <BasicsSection {...props} />
            <Field label="Hasło" value={choice.tagline} onChange={(tagline) => set({ tagline })} maxLength={120} />
          </>
        )}
        {tab === "audience" && <AudienceSection {...props} />}
        {tab === "voice" && <VoiceSection {...props} />}
        {tab === "channels" && (
          <>
            {draft.proposals?.channels_why && <p className="highlight">{draft.proposals?.channels_why}</p>}
            <ChannelsSection {...props} />
          </>
        )}
      </section>
    </>
  );
}

export function LookStep({ draft, choice, set }: StepProps) {
  const { fonts, layouts } = useCatalog();
  const { brand } = choice;
  const headline = draft.proposals?.directions[choice.direction]?.headline ?? brand.name;
  const select = (label: string, key: "heading_font" | "body_font") => (
    <label className="field">
      <span className="field-label">{label}</span>
      <select value={choice[key]} onChange={(e) => set({ [key]: e.target.value })}>
        {fonts.map((name) => <option key={name}>{name}</option>)}
      </select>
    </label>
  );
  return (
    <div className="look">
      <div>
        <section className="card">
          <h2>Kolory</h2>
          <ColorsEditor colors={brand.colors}
            onChange={(key, color) => set({ brand: { ...brand, colors: { ...brand.colors, [key]: color } } })} />
          <h2>Fonty</h2>
          <div className="font-grid">{select("Nagłówki", "heading_font")}{select("Tekst", "body_font")}</div>
          <p className="muted small">Darmowe fonty z polskimi znakami, także do użytku komercyjnego.</p>
        </section>
        <section className="card">
          <h2>Układ grafik</h2>
          <ChoiceGrid options={layouts} selected={[choice.graphic_layout]} multiple={false}
            onToggle={(graphic_layout) => set({ graphic_layout })} />
          <Field label="Styl zdjęć i ujęć" multiline value={choice.style_note} maxLength={1500}
            onChange={(style_note) => set({ style_note })} />
        </section>
      </div>
      <aside>
        <LookPreview colors={brand.colors} font={choice.heading_font} layout={choice.graphic_layout} headline={headline} />
        <div className="look-sample" style={{ background: brand.colors.secondary, color: brand.colors.primary }}>
          <strong style={{ fontFamily: fontFamily(choice.heading_font, "heading") }}>{brand.name}</strong>
          <span style={{ fontFamily: fontFamily(choice.body_font, "body") }}>{choice.tagline}</span>
        </div>
      </aside>
    </div>
  );
}

const PARTS = [
  { key: "agents", title: "Wskazówki dla agentów" },
  { key: "skills", title: "Własne skille marki" },
  { key: "rules", title: "Zasady w pamięci marki" },
  { key: "segments", title: "Odbiorcy w Harbor" },
] as const;
const idOf = (part: string, index: number) => `${part}-${index}`;

/** Propozycja bez pozycji odznaczonych przez użytkownika. */
export function keptCrew(crew: Crew, skipped: ReadonlySet<string>): Crew {
  const kept = <T,>(part: (typeof PARTS)[number]["key"], items: T[]) => items.filter((_, index) => !skipped.has(idOf(part, index)));
  return {
    ...crew, agents: kept("agents", crew.agents), skills: kept("skills", crew.skills), rules: kept("rules", crew.rules),
    segments: kept("segments", crew.segments),
  };
}

export function CrewStep({ crew, skipped, onToggle }: { crew: Crew; skipped: ReadonlySet<string>; onToggle: (id: string) => void }) {
  const { agents } = useCatalog();
  const items: Record<(typeof PARTS)[number]["key"], { title: string; text: string }[]> = {
    agents: crew.agents.map((item) => ({ title: nameOf(agents, item.agent), text: item.note })),
    skills: crew.skills.map((item) => ({ title: item.name, text: item.summary || item.instructions })),
    rules: crew.rules.map((text) => ({ title: "", text })),
    segments: crew.segments.map((item) => ({
      title: `${item.name}${item.age_min && item.age_max ? `, ${item.age_min}–${item.age_max} lat` : ""}`, text: item.persona })),
  };
  return (
    <div className="crew-proposal">
      {PARTS.map(({ key, title }) => items[key].length > 0 && (
        <section key={key} className="card">
          <h2>{title}</h2>
          {items[key].map((item, index) => {
            const id = idOf(key, index);
            return (
              <label key={id} className={`crew-item${skipped.has(id) ? " crew-item-off" : ""}`}>
                <input type="checkbox" checked={!skipped.has(id)} onChange={() => onToggle(id)} />
                <span>{item.title && <strong>{item.title}</strong>}<span>{item.text}</span></span>
              </label>
            );
          })}
        </section>
      ))}
    </div>
  );
}

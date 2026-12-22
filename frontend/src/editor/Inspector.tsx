/** Ustawienia zaznaczonego ujęcia, warstwy albo zdania lektora. */
import type { ReactNode } from "react";
import { Button, Field } from "../components/ui";
import type { EditClip, EditLayer, EditOption, EditSpeech, OpenedEdit, VideoEdit } from "../types";
import {
  clamp, MIN_LENGTH, moveClip, placeLayer, raiseLayer, round, setClip, setLayer, setVoice, spokenText, startsOf, totalOf, type Selection,
} from "./edit";
import { effectStyle } from "./Stage";
import { useFiles } from "./player";

type Change = (edit: VideoEdit, group?: string) => void;
type Props = { opened: OpenedEdit; edit: VideoEdit; selection: Selection; onChange: Change; onReplace: () => void };

export function Inspector({ opened, edit, selection, onChange, onReplace }: Props) {
  const clip = selection?.kind === "clip" && edit.clips.find((one) => one.id === selection.id);
  const layer = selection?.kind === "layer" && edit.layers.find((one) => one.id === selection.id);
  const part = selection?.kind === "voice" && edit.voice.find((one) => one.id === selection.id);
  if (clip) return <ClipSettings key={clip.id} {...{ opened, edit, clip, onChange, onReplace }} />;
  if (layer) return <LayerSettings key={layer.id} {...{ opened, edit, layer, onChange }} />;
  if (part) return <VoiceSettings key={part.id} {...{ opened, edit, part, onChange }} />;
  return <p className="muted">Kliknij ujęcie, warstwę albo zdanie lektora. Tu zobaczysz ustawienia.</p>;
}

function ClipSettings({ opened: { presets, size: [width, height] }, edit, clip, onChange, onReplace }: {
  opened: OpenedEdit; edit: VideoEdit; clip: EditClip; onChange: Change; onReplace: () => void;
}) {
  const files = useFiles();
  const info = files.sources[clip.source];
  const index = edit.clips.indexOf(clip);
  const set = (change: Partial<EditClip>) => onChange(setClip(edit, clip.id, change), `${Object.keys(change)[0]}-${clip.id}`);
  const film = info?.kind === "video" && info.duration !== null ? info.duration : null;
  const cropped = clip.zoom > 1 || (info?.ratio && Math.abs(info.ratio - width / height) > 0.01);

  return (
    <>
      <h2>Ujęcie {index + 1}</h2>
      <p className="muted small clamp-2">{files.name(clip.source)}</p>
      <div className="row editor-actions">
        <Button variant="secondary" onClick={onReplace}>Zamień</Button>
        <Button variant="quiet" disabled={index === 0} onClick={() => onChange(moveClip(edit, clip.id, index - 1))}>Wcześniej</Button>
        <Button variant="quiet" disabled={index === edit.clips.length - 1} onClick={() => onChange(moveClip(edit, clip.id, index + 1))}>Później</Button>
      </div>
      <div className="field-pair">
        <Seconds label="Długość" value={clip.length} low={MIN_LENGTH} high={600} onChange={(length) => set({ length })} />
        {film !== null && (
          <Seconds label="Film od" value={clip.start} low={0} high={Math.max(film - MIN_LENGTH, 0)} onChange={(start) => set({ start })} />
        )}
      </div>
      {film !== null && clip.start + clip.length > film + 0.1 && (
        <p className="notice notice-info">Film jest krótszy niż ujęcie, więc na końcu zostanie ostatnia klatka.</p>
      )}
      {info?.sound && <Slider label="Dźwięk nagrania" value={clip.volume} high={2} onChange={(volume) => set({ volume })} />}
      <Slider label="Przybliżenie" value={clip.zoom} low={1} high={3} onChange={(zoom) => set({ zoom })} />
      {cropped && (
        <>
          <Slider label="Kadr w poziomie" value={clip.x} onChange={(x) => set({ x })} />
          <Slider label="Kadr w pionie" value={clip.y} onChange={(y) => set({ y })} />
        </>
      )}
      <Effects effects={presets.effects} value={clip.effect} picture={files.thumbUrl(clip.source)} onChange={(effect) => set({ effect })} />
      <Choice label="Ruch kadru" options={presets.motions} value={clip.motion} onChange={(motion) => set({ motion })} />
      {index > 0 && <Choice label="Przejście z poprzedniego" options={presets.transitions} value={clip.transition} onChange={(transition) => set({ transition })} />}
    </>
  );
}

const LAYER_NAMES = { text: "Tekst", image: "Obraz", video: "Film na warstwie" };

function LayerSettings({ opened: { presets }, edit, layer, onChange }: {
  opened: OpenedEdit; edit: VideoEdit; layer: EditLayer; onChange: Change;
}) {
  const files = useFiles();
  const total = totalOf(edit), index = edit.layers.indexOf(layer);
  const set = (change: Partial<EditLayer>) => onChange(setLayer(edit, layer.id, change), `${Object.keys(change)[0]}-${layer.id}`);

  return (
    <>
      <h2>{LAYER_NAMES[layer.kind]}</h2>
      {layer.kind === "text" ? (
        <>
          <Field label="Treść" multiline maxLength={2000} value={layer.text} onChange={(text) => set({ text })} />
          <Choice label="Wygląd" options={presets.looks} value={layer.look} onChange={(look) => set({ look })} />
          <Choice label="Kolor" options={presets.colors} value={layer.color} onChange={(color) => set({ color })} />
          <Slider label="Wielkość" value={layer.size} low={0.02} high={0.2} step={0.002} show={(v) => String(Math.round(v * 1000))}
            onChange={(size) => set({ size })} />
          <Slider label="Szerokość wiersza" value={layer.width} low={0.2} high={1} onChange={(width) => set({ width })} />
        </>
      ) : (
        <>
          <p className="muted small clamp-2">{files.name(layer.source)}</p>
          <Slider label="Szerokość" value={layer.width} low={0.05} high={1.5} onChange={(width) => set({ width })} />
          <Choice label="Ramka" options={presets.frames} value={layer.frame} onChange={(frame) => set({ frame })} />
        </>
      )}
      <Slider label="W poziomie" value={layer.x} onChange={(x) => set({ x })} />
      <Slider label="W pionie" value={layer.y} onChange={(y) => set({ y })} />
      <Slider label="Krycie" value={layer.opacity} onChange={(opacity) => set({ opacity })} />
      <Choice label="Wejście" options={presets.entrances} value={layer.enter} onChange={(enter) => set({ enter })} />
      {files.sources[layer.source]?.sound && layer.kind === "video" && (
        <Slider label="Dźwięk filmu" value={layer.volume} high={2} onChange={(volume) => set({ volume })} />
      )}
      {layer.kind !== "text" && (
        <Effects effects={presets.effects} value={layer.effect} picture={files.thumbUrl(layer.source)} onChange={(effect) => set({ effect })} />
      )}
      <div className="field-pair">
        <Seconds label="Pojawia się" value={layer.at} low={0} high={Math.max(total - MIN_LENGTH, 0)}
          onChange={(at) => onChange(placeLayer(edit, layer.id, at), `at-${layer.id}`)} />
        {layer.length !== null && <Seconds label="Trwa" value={layer.length} low={MIN_LENGTH} high={600} onChange={(length) => set({ length })} />}
      </div>
      <label className="editor-check">
        <input type="checkbox" checked={layer.length === null}
          onChange={(e) => set({ length: e.target.checked ? null : round(Math.max(Math.min(3, total - layer.at), MIN_LENGTH)) })} />
        Zostaw do końca rolki
      </label>
      <div className="row editor-actions">
        <Button variant="quiet" disabled={index === edit.layers.length - 1} onClick={() => onChange(raiseLayer(edit, layer.id, 1))}>Na wierzch</Button>
        <Button variant="quiet" disabled={index === 0} onClick={() => onChange(raiseLayer(edit, layer.id, -1))}>Pod spód</Button>
      </div>
    </>
  );
}

function VoiceSettings({ opened, edit, part, onChange }: { opened: OpenedEdit; edit: VideoEdit; part: EditSpeech; onChange: Change }) {
  const clip = edit.clips.findIndex((one) => one.id === part.clip);
  return (
    <>
      <h2>Zdanie lektora</h2>
      <p className="muted small">Jedzie razem z ujęciem {clip + 1}.</p>
      <Field label="Napisy do tego zdania" multiline maxLength={2000} value={spokenText(part, opened.words)}
        hint="Zmienia tylko napisy. Nowe nagranie lektora zamówisz w projekcie."
        onChange={(text) => onChange(setVoice(edit, part.id, { text }), `text-${part.id}`)} />
      <Seconds label="Zaczyna się" value={part.at} low={0} high={startsOf(edit.clips)[part.clip] + 600}
        onChange={(at) => onChange(setVoice(edit, part.id, { at }), `at-${part.id}`)} />
    </>
  );
}

function Effects({ effects, value, picture, onChange }: {
  effects: OpenedEdit["presets"]["effects"]; value: string; picture: string; onChange: (effect: string) => void;
}) {
  return (
    <Group label="Efekt">
      <div className="effect-grid">
        {effects.map(({ key, name }) => (
          <button key={key} type="button" aria-pressed={key === value} onClick={() => onChange(key)}>
            <img src={picture} alt="" style={effectStyle(key)} />
            {name}
          </button>
        ))}
      </div>
    </Group>
  );
}

export function Choice({ label, options, value, onChange }: {
  label: string; options: EditOption[]; value: string; onChange: (key: string) => void;
}) {
  return (
    <Group label={label}>
      <div className="chips">
        {options.map(({ key, name }) => (
          <button key={key} type="button" aria-pressed={key === value} className={`chip${key === value ? " chip-on" : ""}`} onClick={() => onChange(key)}>{name}</button>
        ))}
      </div>
    </Group>
  );
}

function Group({ label, children }: { label: string; children: ReactNode }) {
  return <div className="field" role="group" aria-label={label}><span className="field-label">{label}</span>{children}</div>;
}

const percent = (value: number) => `${Math.round(value * 100)}%`;

export function Slider({ label, value, low = 0, high = 1, step = 0.01, show = percent, onChange }: {
  label: string; value: number; low?: number; high?: number; step?: number; show?: (value: number) => string;
  onChange: (value: number) => void;
}) {
  return (
    <label className="field slider">
      <span className="field-label">{label}<output>{show(value)}</output></span>
      <input type="range" min={low} max={high} step={step} value={value} aria-valuetext={show(value)} onChange={(e) => onChange(Number(e.target.value))} />
    </label>
  );
}

function Seconds({ label, value, low, high, onChange }: {
  label: string; value: number; low: number; high: number; onChange: (value: number) => void;
}) {
  return (
    <label className="field">
      <span className="field-label">{label} (s)</span>
      <input type="number" min={low} max={high} step={0.1} value={Math.round(value * 100) / 100}
        onChange={(e) => { if (e.target.value !== "") onChange(round(clamp(Number(e.target.value), low, high))); }} />
    </label>
  );
}

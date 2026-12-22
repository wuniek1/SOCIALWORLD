/** Zmiany montażu jako czyste funkcje: dostają montaż i zwracają nowy. Lektor i warstwy jadą za swoim ujęciem. */
import type { EditClip, EditLayer, EditSpeech, OpenedEdit, VideoEdit } from "../types";

export const MIN_LENGTH = 0.2;
export type Selection = { kind: "clip" | "layer" | "voice"; id: string } | null;

let created = 0;
export const newId = () => `e${Date.now().toString(36)}${(created++).toString(36)}`;
export const round = (value: number) => Math.round(value * 1000) / 1000;
export const clamp = (value: number, low: number, high: number) => Math.min(Math.max(value, low), high);

/** Początek każdego ujęcia: ujęcia idą jedno po drugim. */
export function startsOf(clips: EditClip[]): Record<string, number> {
  const starts: Record<string, number> = {};
  let position = 0;
  for (const clip of clips) {
    starts[clip.id] = position;
    position = round(position + clip.length);
  }
  return starts;
}

export function totalOf(edit: VideoEdit): number {
  const clips = edit.clips.reduce((sum, clip) => sum + clip.length, 0);
  return round(Math.max(clips, ...edit.voice.map((part) => part.at + part.end - part.start)));
}

export function clipAt(clips: EditClip[], time: number): number {
  let end = 0;
  for (const [index, clip] of clips.entries()) {
    end += clip.length;
    if (time < end - 0.0005) return index;
  }
  return clips.length - 1;
}

/** Dwa zdania lektora nigdy nie brzmią naraz: następne czeka, aż poprzednie się skończy. */
function inTurn(voice: EditSpeech[]): EditSpeech[] {
  let free = 0;
  return [...voice].sort((a, b) => a.at - b.at).map((part) => {
    const at = round(Math.max(part.at, free));
    free = at + part.end - part.start;
    return at === part.at ? part : { ...part, at };
  });
}

/** Nowe ujęcia: co było przy ujęciu, przesuwa się razem z nim, a z usuniętym znika. */
function withClips(edit: VideoEdit, clips: EditClip[]): VideoEdit {
  const before = startsOf(edit.clips), after = startsOf(clips);
  const follow = <T extends { clip: string; at: number }>(part: T): T =>
    part.clip in after && part.clip in before
      ? { ...part, at: round(Math.max(part.at + after[part.clip] - before[part.clip], 0)) } : part;
  return {
    ...edit, clips,
    voice: inTurn(edit.voice.filter((part) => part.clip in after).map(follow)),
    layers: edit.layers.filter((layer) => !layer.clip || layer.clip in after).map(follow),
  };
}

export const setClip = (edit: VideoEdit, id: string, change: Partial<EditClip>): VideoEdit =>
  withClips(edit, edit.clips.map((clip) => (clip.id === id ? { ...clip, ...change } : clip)));

export const setLayer = (edit: VideoEdit, id: string, change: Partial<EditLayer>): VideoEdit =>
  ({ ...edit, layers: edit.layers.map((layer) => (layer.id === id ? { ...layer, ...change } : layer)) });

export const setVoice = (edit: VideoEdit, id: string, change: Partial<EditSpeech>): VideoEdit =>
  ({ ...edit, voice: inTurn(edit.voice.map((part) => (part.id === id ? { ...part, ...change } : part))) });

export function moveClip(edit: VideoEdit, id: string, to: number): VideoEdit {
  const moved = edit.clips.find((clip) => clip.id === id)!;
  const clips = edit.clips.filter((clip) => clip.id !== id);
  clips.splice(to, 0, moved);
  return withClips(edit, clips);
}

/** Warstwa przesunięta na osi czasu należy do ujęcia, nad którym się zaczyna. */
export const placeLayer = (edit: VideoEdit, id: string, at: number): VideoEdit =>
  setLayer(edit, id, { at: round(at), clip: edit.clips[clipAt(edit.clips, at)].id });

export function raiseLayer(edit: VideoEdit, id: string, step: 1 | -1): VideoEdit {
  const index = edit.layers.findIndex((layer) => layer.id === id), to = index + step;
  if (to < 0 || to >= edit.layers.length) return edit;
  const layers = [...edit.layers];
  [layers[index], layers[to]] = [layers[to], layers[index]];
  return { ...edit, layers };
}

export function remove(edit: VideoEdit, selection: Selection): VideoEdit {
  if (selection?.kind === "clip" && edit.clips.length > 1) return withClips(edit, edit.clips.filter((c) => c.id !== selection.id));
  if (selection?.kind === "layer") return { ...edit, layers: edit.layers.filter((layer) => layer.id !== selection.id) };
  if (selection?.kind === "voice") return { ...edit, voice: edit.voice.filter((part) => part.id !== selection.id) };
  return edit;
}

export function insertClip(edit: VideoEdit, clip: EditClip, index: number): VideoEdit {
  const clips = [...edit.clips];
  clips.splice(index, 0, clip);
  return withClips(edit, clips);
}

export const newClip = (source: string, length: number): EditClip => ({
  id: newId(), source, start: 0, length: round(length), zoom: 1, x: 0.5, y: 0.5, effect: "none", motion: "none",
  transition: "cut", volume: 0,
});

export function newLayer(edit: VideoEdit, time: number, layer: Pick<EditLayer, "kind"> & Partial<EditLayer>): EditLayer {
  return {
    id: newId(), clip: edit.clips[clipAt(edit.clips, time)].id, at: round(time), length: 3, x: 0.5, y: 0.5, width: 0.5, opacity: 1,
    enter: "fade", source: "", start: 0, frame: "none", effect: "none", volume: 0, text: "", look: "outline", size: 0.064,
    color: "white", ...layer,
  };
}

type Words = OpenedEdit["words"];
const heardIn = (part: EditSpeech, words: Words) =>
  words.filter((word) => word.start >= part.start - 0.01 && word.start < part.end - 0.01);

export const spokenText = (part: EditSpeech, words: Words) => part.text || heardIn(part, words).map((word) => word.text).join(" ");

/** Zdanie lektora przecina się tylko między słowami, najbliżej wskazanego miejsca. */
function splitVoice(part: EditSpeech, time: number, words: Words): [EditSpeech, EditSpeech] | null {
  const heard = heardIn(part, words), wanted = part.start + time - part.at;
  const cuts = heard.slice(1).map((word) => word.start);
  if (cuts.length === 0) return null;
  const cut = cuts.reduce((best, start) => (Math.abs(start - wanted) < Math.abs(best - wanted) ? start : best));
  const typed = part.text.split(/\s+/).filter(Boolean);
  const first = Math.round((typed.length * (cuts.indexOf(cut) + 1)) / heard.length);
  return [
    { ...part, end: cut, text: typed.slice(0, first).join(" ") },
    { ...part, id: newId(), at: round(part.at + cut - part.start), start: cut, text: typed.slice(first).join(" ") },
  ];
}

/** Można ciąć, gdy po obu stronach zostanie kawałek. */
export function splitable(edit: VideoEdit, selection: Selection, time: number): boolean {
  const inside = (at: number, length: number) => time - at >= MIN_LENGTH && at + length - time >= MIN_LENGTH;
  if (selection?.kind === "layer") {
    const layer = edit.layers.find((one) => one.id === selection.id);
    return !!layer && inside(layer.at, layer.length ?? totalOf(edit) - layer.at);
  }
  if (selection?.kind === "voice") {
    const part = edit.voice.find((one) => one.id === selection.id);
    return !!part && inside(part.at, part.end - part.start);
  }
  const clip = edit.clips[clipAt(edit.clips, time)];
  return inside(startsOf(edit.clips)[clip.id], clip.length);
}

/** Cięcie w miejscu głowicy: zaznaczonej warstwy, zdania lektora albo ujęcia razem z tym, co przy nim jest. */
export function split(edit: VideoEdit, selection: Selection, time: number, words: Words): VideoEdit {
  if (!splitable(edit, selection, time)) return edit;
  if (selection?.kind === "layer") {
    return {
      ...edit, layers: edit.layers.flatMap((layer) => {
        if (layer.id !== selection.id) return [layer];
        const first = round(time - layer.at);
        return [{ ...layer, length: first }, {
          ...layer, id: newId(), at: round(time), start: layer.kind === "video" ? round(layer.start + first) : 0,
          length: layer.length === null ? null : round(layer.length - first),
        }];
      }),
    };
  }
  if (selection?.kind === "voice") {
    return { ...edit, voice: edit.voice.flatMap((part) => (part.id === selection.id ? splitVoice(part, time, words) ?? [part] : [part])) };
  }
  const index = clipAt(edit.clips, time), clip = edit.clips[index];
  const first = round(time - startsOf(edit.clips)[clip.id]);
  const second: EditClip = { ...clip, id: newId(), start: round(clip.start + first), length: round(clip.length - first), transition: "cut" };
  const clips = [...edit.clips];
  clips.splice(index, 1, { ...clip, length: first }, second);
  return {
    ...edit, clips,
    voice: edit.voice.flatMap((part) => {
      if (part.clip !== clip.id || part.at + part.end - part.start <= time) return [part];
      const parts = part.at < time ? splitVoice(part, time, words) : null;
      if (parts) return [parts[0], { ...parts[1], clip: second.id }];
      return [part.at < time ? part : { ...part, clip: second.id }];
    }),
    layers: edit.layers.map((layer) => (layer.clip === clip.id && layer.at >= time - 0.001 ? { ...layer, clip: second.id } : layer)),
  };
}

/** Skoki kadru w dłuższym ujęciu, tak samo jak `montage.cut_points`. */
export function punchAt(time: number, length: number, timing: OpenedEdit["presets"]["timing"]): number {
  if (length < timing.cut_after || time >= length) return 1;
  const parts = Math.max(2, Math.floor(length / timing.cut_every + 0.5));
  return Math.floor((time / length) * parts) % 2 ? timing.punch_in : 1;
}

export const clock = (seconds: number) => {
  const tenths = Math.floor(seconds * 10 + 0.05);
  return `${Math.floor(tenths / 600)}:${((tenths % 600) / 10).toFixed(1).padStart(4, "0").replace(".", ",")}`;
};

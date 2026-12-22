/** Czas podglądu i pliki, z których podgląd korzysta. Klatki rysuje Stage poza Reactem, żeby odtwarzanie było płynne. */
import { createContext, useContext, useEffect, useState, useSyncExternalStore } from "react";
import { api } from "../api";
import type { EditLayer, EditSource, VideoEdit } from "../types";

export class Player {
  time = 0;
  playing = false;
  total = 0;
  audio: AudioContext | null = null;
  private frame = 0;
  private last = 0;
  private readonly listeners = new Set<() => void>();

  subscribe = (listener: () => void) => {
    this.listeners.add(listener);
    return () => { this.listeners.delete(listener); };
  };

  private tell() {
    for (const listener of this.listeners) listener();
  }

  /** Nowa długość rolki: głowica nie zostaje za końcem. */
  resize(total: number) {
    this.total = total;
    if (this.time > total) this.seek(total);
  }

  seek(time: number) {
    this.time = Math.min(Math.max(time, 0), this.total);
    this.tell();
  }

  play() {
    this.audio ??= new AudioContext();
    this.audio.resume();
    if (this.time >= this.total - 0.05) this.time = 0;
    this.playing = true;
    this.last = performance.now();
    this.frame = requestAnimationFrame(this.step);
    this.tell();
  }

  pause() {
    this.playing = false;
    cancelAnimationFrame(this.frame);
    this.tell();
  }

  /** Wyjście z edytora. */
  close() {
    this.pause();
    this.audio?.close();
    this.audio = null;
  }

  toggle() {
    if (this.playing) this.pause();
    else this.play();
  }

  private step = (now: number) => {
    // Karta w tle nie dostaje klatek; po powrocie gramy od miejsca, w którym obraz się zatrzymał.
    this.time += Math.min((now - this.last) / 1000, 0.25);
    this.last = now;
    if (this.time >= this.total) {
      this.time = this.total;
      this.pause();
      return;
    }
    this.tell();
    this.frame = requestAnimationFrame(this.step);
  };
}

export function usePlayer<T extends string | number | boolean>(player: Player, read: (player: Player) => T): T {
  return useSyncExternalStore(player.subscribe, () => read(player));
}

/** Obrazy z serwera: te same, które trafią do pliku. Każdy powstaje raz, a znika razem z edytorem. */
export class Pictures {
  private readonly made = new Map<string, Promise<string>>();

  constructor(private readonly brandId: string, private readonly item: number) {}

  get(body: string): Promise<string> {
    let picture = this.made.get(body);
    if (!picture) {
      picture = api.editPicture(this.brandId, this.item, body);
      picture.catch(() => this.made.delete(body));
      this.made.set(body, picture);
    }
    return picture;
  }

  clear() {
    for (const picture of this.made.values()) picture.then(URL.revokeObjectURL, () => undefined);
    this.made.clear();
  }
}

/** Zapytanie o obraz warstwy: tylko to, od czego zależy jego wygląd, więc przesuwanie niczego nie pobiera. */
export const layerBody = ({ kind, source, width, text, look, size, color, frame, effect }: EditLayer) =>
  JSON.stringify({ layer: { id: "podglad", kind, source, width, text, look, size, color, frame, effect: kind === "image" ? effect : "none" } });

export type EditorFiles = {
  pictures: Pictures; sources: Record<string, EditSource>; fileUrl: (source: string) => string; thumbUrl: (source: string) => string;
  name: (source: string) => string;
};
export const FilesContext = createContext<EditorFiles>(null!);
export const useFiles = () => useContext(FilesContext);

/** Gotowy obraz; zanim powstanie nowy, zostaje poprzedni, a pisanie nie wysyła zapytania po każdej literze. */
export function usePicture(body: string): string {
  const { pictures } = useFiles();
  const [url, setUrl] = useState("");
  useEffect(() => {
    let current = true;
    const timer = window.setTimeout(() => pictures.get(body).then((made) => { if (current) setUrl(made); }, () => undefined), url ? 150 : 0);
    return () => { current = false; window.clearTimeout(timer); };
  }, [body, pictures]);
  return url;
}

/** Opisy źródeł z osi czasu. Gdy lekka kopia nagrania jeszcze powstaje, pytamy co kilka sekund. */
export function useSources(brandId: string, item: number, edit: VideoEdit | null) {
  const [sources, setSources] = useState<Record<string, EditSource>>({});
  const [error, setError] = useState("");
  const used = edit ? [...new Set([
    ...edit.clips.map((clip) => clip.source), ...edit.layers.map((layer) => layer.source), edit.music.source, "voice",
  ])].filter(Boolean).sort().join(" ") : "";

  useEffect(() => {
    let current = true;
    let timer = 0;
    const load = async (wanted: string[]) => {
      const waiting: string[] = [];
      await Promise.all(wanted.map(async (source) => {
        try {
          const info = await api.editSource(brandId, item, source);
          if (current) setSources((known) => ({ ...known, [source]: info }));
          if (!info.ready) waiting.push(source);
        } catch (e) {
          if (current) setError((e as Error).message);
        }
      }));
      if (current && waiting.length) timer = window.setTimeout(() => load(waiting), 3000);
    };
    load(used.split(" ").filter((source) => source && !sources[source]?.ready));
    return () => { current = false; window.clearTimeout(timer); };
  }, [brandId, item, used]);

  return { sources, error };
}

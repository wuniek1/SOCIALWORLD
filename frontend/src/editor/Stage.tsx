/** Podgląd rolki. Składa obraz z tych samych części i liczb co montaż na serwerze (`services/montage.py`). */
import { useEffect, useLayoutEffect, useRef, useState, type PointerEvent } from "react";
import type { EditClip, EditLayer, OpenedEdit, VideoEdit } from "../types";
import { dragging } from "./drag";
import { clamp, clipAt, punchAt, startsOf, type Selection } from "./edit";
import { layerBody, useFiles, usePicture, usePlayer, type Player } from "./player";

const DRIFT_ALLOWED = 0.15; // s; mniejszej różnicy nie słychać i nie widać, a każde przewinięcie to krótka przerwa
const MUSIC_FADE = 1.5;
const PRELOAD = 2; // s przed wejściem warstwy z filmem

type Props = {
  opened: OpenedEdit; edit: VideoEdit; captions: OpenedEdit["captions"]; player: Player; selection: Selection;
  onSelect: (selection: Selection) => void; onLayer: (id: string, change: Partial<EditLayer>, drag: string) => void;
};

/** Efekty kolorów jako filtry SVG: ta sama macierz co w pliku. */
export function EffectFilters({ effects }: { effects: OpenedEdit["presets"]["effects"] }) {
  return (
    <svg className="visually-hidden" aria-hidden>
      {effects.filter((effect) => effect.matrix.length > 0).map(({ key, matrix: m }) => (
        <filter key={key} id={`efekt-${key}`} colorInterpolationFilters="sRGB">
          <feColorMatrix values={[0, 4, 8].map((r) => `${m[r]} ${m[r + 1]} ${m[r + 2]} 0 ${m[r + 3]}`).join(" ") + " 0 0 0 1 0"} />
        </filter>
      ))}
    </svg>
  );
}

export const effectStyle = (effect: string) => (effect === "none" ? undefined : { filter: `url(#efekt-${effect})` });

const transitionOf = (clip: EditClip, index: number, seconds: number) =>
  index === 0 || clip.transition === "cut" ? 0 : Math.min(seconds, clip.length / 2);

const asked = new WeakMap<HTMLMediaElement, number>();

/** Ustawia film albo dźwięk w podanym miejscu i pilnuje, żeby nie uciekał. W trakcie przewijania czeka: po nim Stage
 * rysuje jeszcze raz (onSeeked). Zatrzymany film pytamy o to samo miejsce tylko raz, bo może zaczynać się później niż w zerze. */
function sync(media: HTMLMediaElement, wanted: number, playing: boolean) {
  const end = Number.isFinite(media.duration) ? Math.max(media.duration - 0.04, 0) : Infinity;
  const inside = clamp(wanted, 0, end), ended = wanted >= end;
  const away = playing && !ended ? Math.abs(media.currentTime - inside) > DRIFT_ALLOWED : asked.get(media) !== inside;
  if (away && !media.seeking && media.readyState > 0) {
    asked.set(media, inside);
    media.currentTime = inside;
  }
  if (playing && !ended && media.paused) media.play().catch(() => undefined);
  if ((!playing || ended) && !media.paused) media.pause();
}

/** Głośność przez Web Audio, bo sam element nie zagra głośniej niż oryginał. */
function useVolume(player: Player) {
  const gains = useRef(new WeakMap<HTMLMediaElement, GainNode>());
  return (media: HTMLMediaElement, volume: number) => {
    media.muted = volume <= 0;
    if (!player.audio || volume <= 0) return;
    let gain = gains.current.get(media);
    if (!gain) {
      gain = player.audio.createGain();
      player.audio.createMediaElementSource(media).connect(gain).connect(player.audio.destination);
      gains.current.set(media, gain);
    }
    gain.gain.value = volume;
  };
}

export function Stage({ opened, edit, captions, player, selection, onSelect, onLayer }: Props) {
  const files = useFiles();
  const { timing, frames } = opened.presets;
  const [width, height] = opened.size;
  const room = useRef<HTMLDivElement>(null);
  const [scale, setScale] = useState(0.2);
  const root = useRef<HTMLDivElement>(null);
  const voice = useRef<HTMLAudioElement>(null);
  const music = useRef<HTMLAudioElement>(null);
  const caption = useRef<HTMLImageElement>(null);
  const setVolume = useVolume(player);
  const starts = startsOf(edit.clips);
  const active = usePlayer(player, ({ time }) => clipAt(edit.clips, time));
  const films = usePlayer(player, ({ time }) => edit.layers.filter((layer) => layer.kind === "video"
    && time >= layer.at - PRELOAD && time < layer.at + (layer.length ?? Infinity)).map((layer) => layer.id).join(" ")).split(" ");

  useEffect(() => {
    const observer = new ResizeObserver(([{ contentRect }]) =>
      setScale(Math.max(Math.min(contentRect.width / width, contentRect.height / height), 0.05)));
    observer.observe(room.current!);
    return () => observer.disconnect();
  }, [width, height]);

  const styleOf = (captionStyle: string, text: string, word: number | null) =>
    JSON.stringify({ caption: text, active: word, style: captionStyle });

  function drawClip(index: number, time: number) {
    const clip = edit.clips[index];
    const element = clip && root.current?.querySelector<HTMLElement>(`[data-clip="${clip.id}"]`);
    if (!element) return;
    const at = time - starts[clip.id], next = edit.clips[index + 1];
    const entering = transitionOf(clip, index, timing.transition);
    const leaving = next ? transitionOf(next, index + 1, timing.transition) : 0;
    const past = at - clip.length;
    const last = index === edit.clips.length - 1;
    const visible = at >= 0 && (past < leaving || last);
    element.style.visibility = visible ? "visible" : "hidden";
    if (visible) {
      const share = entering && at < entering ? at / entering : 1;
      const out = leaving && past >= 0 ? past / leaving : 0;
      const smooth = (low: number, high: number, value: number) => {
        const t = clamp((value - low) / (high - low), 0, 1);
        return t * t * (3 - 2 * t);
      };
      // xfade fadeblack: najpierw gaśnie poprzednie ujęcie, potem z czerni wychodzi następne (sumują się na czarnym tle).
      let opacity = 1, slide = 0, blend = "normal";
      if (share < 1 && clip.transition === "fade") opacity = share;
      if (share < 1 && clip.transition === "slideleft") slide = 1 - share;
      if (share < 1 && clip.transition === "fadeblack") { opacity = share * (1 - smooth(0.2, 1, 1 - share)); blend = "plus-lighter"; }
      if (out && next.transition === "slideleft") slide = -out;
      if (out && next.transition === "fadeblack") opacity = (1 - out) * smooth(0.8, 1, 1 - out);
      element.style.opacity = String(opacity);
      element.style.mixBlendMode = blend;
      element.style.transform = slide ? `translateX(${slide * 100}%)` : "";
      const progress = clamp(at / clip.length, 0, 1);
      const zoom = clip.motion === "in" ? 1 + timing.drift * progress : clip.motion === "out" ? 1 + timing.drift * (1 - progress)
        : clip.motion === "punch" ? punchAt(at, clip.length, timing) : 1;
      (element.firstElementChild as HTMLElement).style.transform = zoom === 1 ? "" : `scale(${zoom})`;
    }
    const film = element.querySelector("video");
    if (film) {
      sync(film, clip.start + Math.max(at, 0), player.playing && visible);
      setVolume(film, visible && past < 0 ? clip.volume * (files.sources[clip.source]?.gain ?? 1) : 0);
    }
  }

  function drawLayer(layer: EditLayer, time: number) {
    const element = root.current?.querySelector<HTMLElement>(`[data-layer="${layer.id}"]`);
    if (!element) return;
    const length = Math.min(layer.length ?? player.total, player.total - layer.at), at = time - layer.at;
    const visible = at >= 0 && at < length;
    element.style.display = visible ? "" : "none";
    const edge = Math.min(timing.entrance, length / 2);
    const fade = layer.enter === "none" ? 1 : clamp(Math.min(at / edge, (length - at) / edge), 0, 1);
    const away = (1 - clamp(at / timing.entrance, 0, 1)) ** 3 * timing.slide;
    const left = layer.x * width + (layer.enter === "side" ? away * width : 0);
    const top = layer.y * height + (layer.enter === "up" ? away * height : 0);
    element.style.transform = `translate(${left}px, ${top}px) translate(-50%, -50%)`;
    // Krycie osobno dla filmu i jego ramki, bo tak nakłada je montaż.
    for (const part of element.querySelectorAll<HTMLElement>("[data-part]")) part.style.opacity = String(layer.opacity * fade);
    const film = element.querySelector("video");
    if (film) {
      sync(film, layer.start + Math.max(at, 0), player.playing && visible);
      setVolume(film, visible ? layer.volume * (files.sources[layer.source]?.gain ?? 1) : 0);
    }
  }

  function drawCaption(time: number) {
    const image = caption.current!;
    const now = captions.find((one) => time >= one.start && time < one.end);
    if (!now) { image.style.visibility = "hidden"; image.dataset.body = ""; return; }
    const body = styleOf(edit.captions.style, now.text, now.active);
    if (image.dataset.body === body) return;
    image.dataset.body = body;
    files.pictures.get(body).then((url) => {
      if (image.dataset.body !== body) return;
      image.src = url;
      image.style.visibility = "visible";
    }, () => undefined);
  }

  function drawSound(time: number) {
    const part = edit.voice.find((one) => time >= one.at && time < one.at + one.end - one.start);
    if (voice.current) {
      if (part) { sync(voice.current, part.start + time - part.at, player.playing); setVolume(voice.current, edit.voice_volume); }
      else voice.current.pause();
    }
    const track = music.current;
    if (track && Number.isFinite(track.duration)) {
      sync(track, time % track.duration, player.playing);
      setVolume(track, edit.music.volume * clamp((player.total - time) / MUSIC_FADE, 0, 1));
    }
  }

  const draw = useRef(() => undefined as void);
  draw.current = () => {
    const { time } = player;
    for (const index of [active - 1, active, active + 1]) drawClip(index, time);
    for (const layer of edit.layers) drawLayer(layer, time);
    drawCaption(time);
    drawSound(time);
  };
  useLayoutEffect(() => draw.current());
  useEffect(() => {
    const leave = player.subscribe(() => draw.current());
    return () => { leave(); player.close(); };
  }, [player]);

  // Napisy z najbliższych sekund pobieramy wcześniej, żeby słowo pojawiło się na czas.
  const ahead = usePlayer(player, ({ time }) => Math.floor(time / 2));
  useEffect(() => {
    const soon = captions.filter((one) => one.end >= ahead * 2 && one.start <= ahead * 2 + 5);
    for (const one of soon) files.pictures.get(styleOf(edit.captions.style, one.text, one.active)).catch(() => undefined);
  }, [ahead, captions, edit.captions.style, files.pictures]);

  const redraw = () => draw.current();
  const mounted = edit.clips.map((clip, index) => ({ clip, index })).filter(({ index }) => Math.abs(index - active) <= 1);

  return (
    <div className="stage-room" ref={room} onPointerDown={(event) => { if (event.target === event.currentTarget) onSelect(null); }}>
      <div className="stage" style={{ width: width * scale, height: height * scale }}>
        <div ref={root} className="stage-frame" style={{ width, height, transform: `scale(${scale})` }}>
          {mounted.map(({ clip, index }) => (
            <ClipView key={clip.id} clip={clip} size={opened.size} onReady={redraw} onSelect={() => onSelect({ kind: "clip", id: clip.id })}
              name={`Ujęcie ${index + 1}`} />
          ))}
          <div className="stage-layers">
            {edit.layers.map((layer) => (
              <LayerView key={layer.id} layer={layer} size={opened.size} scale={scale} onReady={redraw} mounted={films.includes(layer.id)}
                frame={frames.find((frame) => frame.key === layer.frame)!} selected={selection?.kind === "layer" && selection.id === layer.id}
                onSelect={() => onSelect({ kind: "layer", id: layer.id })} onChange={(change, drag) => onLayer(layer.id, change, drag)} />
            ))}
            <img ref={caption} className="stage-caption" alt="" style={{ top: opened.caption_top * height, visibility: "hidden" }} />
          </div>
        </div>
      </div>
      {edit.voice.length > 0 && <audio ref={voice} src={files.fileUrl("voice")} preload="auto" onLoadedMetadata={redraw} onSeeked={redraw} />}
      {edit.music.source && <audio ref={music} src={files.fileUrl(edit.music.source)} preload="auto" loop onLoadedMetadata={redraw} onSeeked={redraw} />}
    </div>
  );
}

function ClipView({ clip, size: [width, height], name, onReady, onSelect }: {
  clip: EditClip; size: [number, number]; name: string; onReady: () => void; onSelect: () => void;
}) {
  const { sources, fileUrl, thumbUrl } = useFiles();
  const info = sources[clip.source];
  const ratio = info?.ratio ?? width / height;
  const shown = Math.max(width * clip.zoom, height * clip.zoom * ratio);
  const style = { width: shown, height: shown / ratio, left: (width - shown) * clip.x, top: (height - shown / ratio) * clip.y };
  return (
    <div className="stage-clip" data-clip={clip.id} onPointerDown={onSelect}>
      <div className="stage-motion" style={effectStyle(clip.effect)}>
        {info && (info.kind === "image" ? <img src={fileUrl(clip.source)} alt={name} style={style} />
          : info.ready ? <video src={fileUrl(clip.source)} style={style} preload="auto" playsInline onLoadedMetadata={onReady} onSeeked={onReady} aria-label={name} />
          : <img src={thumbUrl(clip.source)} alt={name} style={style} />)}
      </div>
      {info && !info.ready && <p className="stage-wait">Przygotowuję podgląd nagrania…</p>}
    </div>
  );
}

function LayerView({ layer, size: [width, height], scale, frame, selected, mounted, onReady, onSelect, onChange }: {
  layer: EditLayer; size: [number, number]; scale: number; frame: OpenedEdit["presets"]["frames"][number]; selected: boolean;
  mounted: boolean; onReady: () => void; onSelect: () => void; onChange: (change: Partial<EditLayer>, drag: string) => void;
}) {
  const { sources, fileUrl, thumbUrl } = useFiles();
  const picture = usePicture(layerBody(layer));
  const info = sources[layer.source];
  const wide = Math.max(2, Math.round((width * layer.width) / 2) * 2);
  const film = { width: wide, height: frame.square ? wide : Math.round(wide / (info?.ratio ?? 1) / 2) * 2 };

  /** Przeciąganie w pikselach ekranu zamienia się na ułamek kadru. */
  function drag(event: PointerEvent, change: (dx: number, dy: number) => Partial<EditLayer>) {
    event.preventDefault();
    event.stopPropagation();
    onSelect();
    dragging(event, (dx, dy, name) => onChange(change(dx / scale / width, dy / scale / height), name));
  }

  // Bliski środek kadru przyciąga warstwę, żeby łatwo było ją wyśrodkować.
  const centered = (value: number) => (Math.abs(value - 0.5) < 0.012 ? 0.5 : clamp(Math.round(value * 1000) / 1000, -0.5, 1.5));
  const move = (dx: number, dy: number) => ({ x: centered(layer.x + dx), y: centered(layer.y + dy) });
  const resize = (dx: number) => layer.kind === "text"
    ? { size: clamp(layer.size * (1 + dx * 2.5), 0.02, 0.3) } : { width: clamp(layer.width + dx * 2, 0.03, 2) };

  return (
    <div className={`stage-layer${selected ? " stage-selected" : ""}`} data-layer={layer.id} onPointerDown={(event) => drag(event, move)}
      style={{ "--outline": `${2 / scale}px` } as React.CSSProperties}>
      {layer.kind === "video" && (
        <div data-part className="stage-film" style={{ ...film, borderRadius: frame.radius * wide }}>
          {mounted && info?.ready
            ? <video src={fileUrl(layer.source)} style={effectStyle(layer.effect)} preload="auto" playsInline onLoadedMetadata={onReady} onSeeked={onReady} />
            : <img src={thumbUrl(layer.source)} alt="" style={effectStyle(layer.effect)} />}
        </div>
      )}
      {picture && (
        <img data-part src={picture} alt={layer.text} draggable={false} onLoad={onReady} className={layer.kind === "video" ? "stage-ring" : ""}
          style={layer.kind === "image" ? { width: Math.max(2, Math.round(width * layer.width)) } : undefined} />
      )}
      {selected && (
        <span className="stage-handle" style={{ width: 16 / scale, height: 16 / scale }} onPointerDown={(event) => drag(event, resize)} />
      )}
    </div>
  );
}

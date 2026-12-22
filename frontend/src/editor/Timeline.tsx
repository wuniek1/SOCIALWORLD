/** Oś czasu: teksty i obrazy nad ujęciami, pod nimi lektor i muzyka. */
import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent, type ReactNode } from "react";
import type { EditLayer, VideoEdit, OpenedEdit } from "../types";
import { dragging } from "./drag";
import {
  clamp, clock, MIN_LENGTH, moveClip, placeLayer, round, setClip, setLayer, setVoice, spokenText, startsOf, totalOf, type Selection,
} from "./edit";
import { useFiles, usePlayer, type Player } from "./player";

const SNAP = 7; // px
const RULER = [0.5, 1, 2, 5, 10, 15, 30, 60, 120];

type Props = {
  edit: VideoEdit; words: OpenedEdit["words"]; player: Player; selection: Selection; zoom: number;
  onSelect: (selection: Selection) => void; onChange: (edit: VideoEdit, drag?: string) => void;
};
type Edge = "start" | "end" | null;

/** Warstwy, które trwają w tym samym czasie, dostają osobne wiersze. */
function lanes(layers: EditLayer[], total: number): EditLayer[][] {
  const rows: EditLayer[][] = [];
  const end = (layer: EditLayer) => layer.at + (layer.length ?? total - layer.at);
  for (const layer of [...layers].sort((a, b) => a.at - b.at)) {
    const row = rows.find((one) => end(one[one.length - 1]) <= layer.at + 0.01);
    if (row) row.push(layer);
    else rows.push([layer]);
  }
  return rows.length ? rows : [[]];
}

export function Timeline({ edit, words, player, selection, zoom, onSelect, onChange }: Props) {
  const files = useFiles();
  const scroll = useRef<HTMLDivElement>(null);
  const [room, setRoom] = useState(800);
  const [target, setTarget] = useState<number | null>(null);
  const total = totalOf(edit), starts = startsOf(edit.clips);
  const px = Math.max(((room - 24) / Math.max(total, 1)) * zoom, 4); // zoom 1: cała rolka na ekranie
  const step = RULER.find((one) => one * px >= 64) ?? 300;
  const playing = usePlayer(player, (one) => one.playing);
  const second = usePlayer(player, (one) => Math.floor(one.time * 4));

  useEffect(() => {
    const observer = new ResizeObserver(([{ contentRect }]) => setRoom(contentRect.width - 104));
    observer.observe(scroll.current!);
    return () => observer.disconnect();
  }, []);

  // Podczas odtwarzania widok idzie za głowicą.
  useEffect(() => {
    const view = scroll.current!, head = player.time * px, width = view.clientWidth - 104;
    if (playing && (head < view.scrollLeft || head > view.scrollLeft + width - 40)) view.scrollLeft = head - 40;
  }, [second, playing, px, player]);

  const drag = (event: PointerEvent, move: (seconds: number, name: string) => void, done?: () => void) =>
    dragging(event, (dx, _dy, name) => move(dx / px, name), done);

  function scrub(event: PointerEvent) {
    const left = event.currentTarget.getBoundingClientRect().left;
    const show = (clientX: number) => player.seek((clientX - left) / px);
    player.pause();
    show(event.clientX);
    const from = event.clientX;
    drag(event, (seconds) => show(from + seconds * px));
  }

  /** Brzeg warstwy przyciąga się do cięć i do głowicy. */
  function snapped(time: number): number {
    const points = [0, player.time, total, ...edit.clips.map((clip) => round(starts[clip.id] + clip.length))];
    const near = points.reduce((best, point) => (Math.abs(point - time) < Math.abs(best - time) ? point : best));
    return Math.abs(near - time) * px < SNAP ? near : time;
  }

  // Każda zmiana liczy się od montażu z początku przeciągania, więc cofnięcie ręki przywraca wszystko.
  function dragClip(event: PointerEvent, id: string, edge: Edge) {
    const clip = edit.clips.find((one) => one.id === id)!;
    const duration = files.sources[clip.source]?.kind === "image" ? Infinity : files.sources[clip.source]?.duration ?? Infinity;
    if (edge) {
      drag(event, (seconds, name) => {
        if (edge === "end") {
          const longest = Math.max(duration - clip.start, clip.length);
          onChange(setClip(edit, id, { length: round(clamp(clip.length + seconds, MIN_LENGTH, longest)) }), name);
        } else {
          const still = duration === Infinity;
          const cut = clamp(seconds, still ? -Infinity : -clip.start, clip.length - MIN_LENGTH);
          onChange(setClip(edit, id, { start: still ? 0 : round(clip.start + cut), length: round(clip.length - cut) }), name);
        }
      });
      return;
    }
    const others = edit.clips.filter((one) => one.id !== id);
    const center = starts[id] + clip.length / 2;
    let to = edit.clips.indexOf(clip);
    drag(event, (seconds) => {
      to = others.filter((one) => starts[one.id] + one.length / 2 < center + seconds).length;
      setTarget(to);
    }, () => { setTarget(null); onChange(moveClip(edit, id, to)); });
  }

  function dragLayer(event: PointerEvent, layer: EditLayer, edge: Edge) {
    const length = layer.length ?? total - layer.at, end = layer.at + length;
    const film = layer.kind === "video" ? files.sources[layer.source]?.duration ?? Infinity : Infinity;
    drag(event, (seconds, name) => {
      if (edge === "end") {
        const to = clamp(snapped(end + seconds), layer.at + MIN_LENGTH, Math.min(total, layer.at + film - layer.start));
        onChange(setLayer(edit, layer.id, { length: round(to - layer.at) }), name);
      } else if (edge === "start") {
        const from = clamp(snapped(layer.at + seconds), layer.kind === "video" ? Math.max(layer.at - layer.start, 0) : 0, end - MIN_LENGTH);
        const changed = setLayer(edit, layer.id, {
          length: layer.length === null ? null : round(end - from), start: layer.kind === "video" ? round(layer.start + from - layer.at) : 0,
        });
        onChange(placeLayer(changed, layer.id, from), name);
      } else {
        const from = clamp(layer.at + seconds, 0, total - MIN_LENGTH), head = snapped(from), tail = snapped(from + length) - length;
        onChange(placeLayer(edit, layer.id, Math.max(head !== from ? head : tail, 0)), name);
      }
    });
  }

  function dragVoice(event: PointerEvent, id: string, edge: Edge) {
    const part = edit.voice.find((one) => one.id === id)!;
    const near = (list: number[], wanted: number) =>
      list.reduce((best, one) => (Math.abs(one - wanted) < Math.abs(best - wanted) ? one : best), list[0] ?? wanted);
    drag(event, (seconds, name) => {
      if (edge === "start") {
        const start = near(words.map((word) => word.start).filter((start) => start < part.end - 0.1), part.start + seconds);
        onChange(setVoice(edit, id, { start, at: round(Math.max(part.at + start - part.start, 0)) }), name);
      } else if (edge === "end") {
        onChange(setVoice(edit, id, { end: near(words.map((word) => word.end).filter((end) => end > part.start + 0.1), part.end + seconds) }), name);
      } else onChange(setVoice(edit, id, { at: round(Math.max(part.at + seconds, 0)) }), name);
    });
  }

  const chosen = (kind: "clip" | "layer" | "voice", id: string) => selection?.kind === kind && selection.id === id;
  const item = (kind: "clip" | "layer" | "voice", id: string, at: number, length: number, label: string, className: string,
    onDrag: (event: PointerEvent, edge: Edge) => void, onArrow: (step: number) => void, content: ReactNode, picture?: string) => (
      <Item key={id} label={label} className={className} left={at * px} width={length * px} selected={chosen(kind, id)} picture={picture}
        onSelect={() => onSelect({ kind, id })} onDrag={onDrag} onArrow={onArrow}>{content}</Item>
    );

  const layerRow = (row: EditLayer[], className: string) => row.map((layer) => {
    const name = layer.kind === "text" ? layer.text || "Pusty tekst" : files.name(layer.source);
    return item("layer", layer.id, layer.at, Math.min(layer.length ?? total, total - layer.at), `Warstwa: ${name}`, className, (event, edge) => dragLayer(event, layer, edge),
      (step) => onChange(placeLayer(edit, layer.id, clamp(layer.at + step, 0, total - MIN_LENGTH)), `arrow-${layer.id}`), name);
  });
  const texts = lanes(edit.layers.filter((layer) => layer.kind === "text"), total);
  const pictures = lanes(edit.layers.filter((layer) => layer.kind !== "text"), total);
  const others = edit.clips.filter((clip) => selection?.id !== clip.id);
  const mark = target === null ? null : target < others.length ? starts[others[target].id]
    : starts[others[others.length - 1].id] + others[others.length - 1].length;

  return (
    <div className="timeline" ref={scroll}>
      <div className="timeline-body" style={{ width: total * px + 128 }}>
        <div className="timeline-row timeline-ruler">
          <span />
          <div className="lane" onPointerDown={scrub}>
            {Array.from({ length: Math.floor(total / step) + 1 }, (_, n) => (
              <i key={n} style={{ left: n * step * px }}>{step < 1 ? clock(n * step) : clock(n * step).slice(0, -2)}</i>
            ))}
            <Playhead className="playhead-knob" player={player} px={px} />
          </div>
        </div>
        {texts.map((row, n) => <Row key={`t${n}`} name={n ? "" : "Tekst"} onScrub={scrub}>{layerRow(row, "item-text")}</Row>)}
        {pictures.map((row, n) => <Row key={`g${n}`} name={n ? "" : "Warstwy"} onScrub={scrub}>{layerRow(row, "item-layer")}</Row>)}
        <Row name="Ujęcia" className="timeline-clips" onScrub={scrub}>
          {edit.clips.map((clip, index) => item("clip", clip.id, starts[clip.id], clip.length, `Ujęcie ${index + 1}: ${files.name(clip.source)}`, "item-clip",
            (event, edge) => dragClip(event, clip.id, edge),
            (step) => onChange(moveClip(edit, clip.id, clamp(index + Math.sign(step), 0, edit.clips.length - 1)), `arrow-${clip.id}`),
            <b>{index + 1} · {files.name(clip.source)}{clip.volume > 0 && " ♪"}</b>, files.thumbUrl(clip.source)))}
          {mark !== null && <i className="timeline-mark" style={{ left: mark * px }} />}
        </Row>
        <Row name="Lektor" onScrub={scrub}>
          {edit.voice.map((part) => {
            const text = spokenText(part, words);
            return item("voice", part.id, part.at, part.end - part.start, `Lektor: ${text}`, "item-voice", (event, edge) => dragVoice(event, part.id, edge),
              (step) => onChange(setVoice(edit, part.id, { at: round(Math.max(part.at + step, 0)) }), `arrow-${part.id}`), text);
          })}
        </Row>
        <Row name="Muzyka" onScrub={scrub}>
          {edit.music.source && <div className="item item-music" style={{ width: total * px - 2 }}>{files.name(edit.music.source)}</div>}
        </Row>
        <Playhead className="playhead" player={player} px={px} />
      </div>
    </div>
  );
}

function Row({ name, className = "", onScrub, children }: {
  name: string; className?: string; onScrub: (event: PointerEvent) => void; children: ReactNode;
}) {
  return (
    <div className={`timeline-row ${className}`}>
      <span>{name}</span>
      <div className="lane" onPointerDown={(event) => { if (event.target === event.currentTarget) onScrub(event); }}>{children}</div>
    </div>
  );
}

function Item({ label, className, left, width, selected, picture, onSelect, onDrag, onArrow, children }: {
  label: string; className: string; left: number; width: number; selected: boolean; picture?: string;
  onSelect: () => void; onDrag: (event: PointerEvent, edge: Edge) => void; onArrow: (step: number) => void; children: ReactNode;
}) {
  function press(event: PointerEvent, edge: Edge) {
    if (event.button !== 0) return;
    event.stopPropagation();
    onSelect();
    onDrag(event, edge);
  }
  function key(event: KeyboardEvent) {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    onArrow(event.key === "ArrowLeft" ? -0.1 : 0.1);
  }
  return (
    <button type="button" className={`item ${className}`} aria-pressed={selected} aria-label={label} title={label}
      style={{ left, width: Math.max(width - 2, 6), backgroundImage: picture && `url("${picture}")` }}
      onClick={onSelect} onKeyDown={key} onPointerDown={(event) => press(event, null)}>
      <span className="item-name">{children}</span>
      {selected && <span className="item-edge item-start" onPointerDown={(event) => press(event, "start")} />}
      {selected && <span className="item-edge item-end" onPointerDown={(event) => press(event, "end")} />}
    </button>
  );
}

function Playhead({ className, player, px }: { className: string; player: Player; px: number }) {
  const time = usePlayer(player, (one) => one.time);
  return <div className={className} style={{ transform: `translateX(${time * px}px)` }} aria-hidden />;
}

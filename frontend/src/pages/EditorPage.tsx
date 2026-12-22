import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api";
import logo from "../assets/brand/logo.svg";
import { Button, ConfirmButton, ErrorNotice, Hint, IconButton, Loading } from "../components/ui";
import { AddPanel } from "../editor/AddPanel";
import {
  clipAt, clock, insertClip, newClip, newLayer, remove, round, setClip, setLayer, split, splitable, startsOf, totalOf, type Selection,
} from "../editor/edit";
import { Inspector } from "../editor/Inspector";
import { FilesContext, Pictures, Player, usePlayer, useSources, type EditorFiles } from "../editor/player";
import { EffectFilters, Stage } from "../editor/Stage";
import { Timeline } from "../editor/Timeline";
import type { EditLayer, OpenedEdit, VideoEdit } from "../types";
import { useLoad } from "../useLoad";

const SAVE_AFTER = 800; // ms bez zmian
const GROUP_MS = 1000; // kolejne ruchy tego samego suwaka cofają się jednym krokiem
const HISTORY = 100;

/** Edytor rolki: otwiera montaż Załogi, zapisuje zmiany na bieżąco, a nowy plik robi dopiero na życzenie. */
export function EditorPage() {
  const { brandId = "", itemId = "" } = useParams();
  const item = Number(itemId);
  const { data, error, reload } = useLoad(() => api.openEdit(brandId, item), [brandId, item]);
  const [opening, setOpening] = useState(0);
  const back = `/marka/${brandId}/produkcja?widok=projekty&projekt=${item}`;
  if (error || !data) {
    return (
      <main className="page page-narrow">
        {error ? <><ErrorNotice message={error} /><Link className="button button-secondary" to={back}>Wróć do projektu</Link></> : <Loading />}
      </main>
    );
  }
  return <Editor key={opening} brandId={brandId} item={item} back={back} opened={data}
    onReset={async () => { await reload(); setOpening(opening + 1); }} />;
}

type SaveState = "saved" | "waiting" | "failed";

/** Montaż z historią cofania i zapisem roboczym, który sam wysyła ostatnią wersję. */
function useEdit(brandId: string, item: number, opened: OpenedEdit) {
  const [edit, setEdit] = useState(opened.edit);
  const [captions, setCaptions] = useState(opened.captions);
  const [past, setPast] = useState<VideoEdit[]>([]);
  const [future, setFuture] = useState<VideoEdit[]>([]);
  const [state, setState] = useState<SaveState>("saved");
  const [error, setError] = useState("");
  const [touched, setTouched] = useState(false);
  const newest = useRef(opened.edit);
  const stored = useRef(opened.edit);
  const last = useRef({ group: "", at: 0 });
  const timer = useRef(0);

  const sending = useRef(Promise.resolve());

  // Zapisy idą po kolei, więc starsza wersja nigdy nie nadpisze nowszej.
  const save = useCallback(() => {
    window.clearTimeout(timer.current);
    const turn = sending.current.then(async () => {
      const sent = newest.current;
      if (sent === stored.current) return;
      try {
        const answer = await api.saveEdit(brandId, item, sent);
        stored.current = sent;
        if (newest.current !== sent) return;
        setCaptions(answer.captions);
        setState("saved");
        setError("");
      } catch (e) {
        setState("failed");
        setError((e as Error).message);
        throw e;
      }
    });
    sending.current = turn.catch(() => undefined);
    return turn;
  }, [brandId, item]);

  /** Porzuca niezapisane zmiany i czeka na zapis, który już trwa. */
  const discard = () => {
    window.clearTimeout(timer.current);
    stored.current = newest.current;
    return sending.current;
  };

  const show = (next: VideoEdit) => {
    newest.current = next;
    setEdit(next);
    setState("waiting");
    setTouched(true);
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => save().catch(() => undefined), SAVE_AFTER);
  };

  const change = (next: VideoEdit, group = "") => {
    if (next === edit) return;
    const now = performance.now();
    const same = group !== "" && group === last.current.group && (group.startsWith("drag") || now - last.current.at < GROUP_MS);
    if (!same) setPast((list) => [...list.slice(-HISTORY), edit]);
    last.current = { group, at: now };
    setFuture([]);
    show(next);
  };

  const step = (from: VideoEdit[], setFrom: typeof setPast, setTo: typeof setPast) => () => {
    if (from.length === 0) return;
    setFrom(from.slice(0, -1));
    setTo((list) => [...list, edit]);
    last.current = { group: "", at: 0 };
    show(from[from.length - 1]);
  };

  // Wyjście z edytora zapisuje to, co jeszcze czeka; zamknięcie karty najpierw pyta.
  useEffect(() => () => { save().catch(() => undefined); }, [save]);
  useEffect(() => {
    if (state === "saved") return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [state]);

  return {
    edit, captions, state, error, touched, change, save, discard, undo: step(past, setPast, setFuture), redo: step(future, setFuture, setPast),
    canUndo: past.length > 0, canRedo: future.length > 0,
  };
}

function Editor({ brandId, item, back, opened, onReset }: {
  brandId: string; item: number; back: string; opened: OpenedEdit; onReset: () => Promise<void>;
}) {
  const { edit, captions, change, save, undo, redo, ...work } = useEdit(brandId, item, opened);
  const [player] = useState(() => new Player());
  const [pictures] = useState(() => new Pictures(brandId, item));
  const [selection, select] = useState<Selection>(null);
  const [replacing, setReplacing] = useState(false);
  const [zoom, setZoom] = useState(1);
  const [file, setFile] = useState<{ status: "idle" | "making" | "done"; error: string; version: string }>({ status: "idle", error: "", version: "" });
  const { sources, error: sourceError } = useSources(brandId, item, edit);
  const media = useLoad(() => api.media(brandId, "", ""), [brandId]);
  const total = totalOf(edit);
  player.total = total;
  useEffect(() => player.resize(total), [player, total]);
  useEffect(() => () => pictures.clear(), [pictures]);

  const assets = media.data?.assets;
  const files = useMemo<EditorFiles>(() => ({
    pictures, sources,
    fileUrl: (source) => api.editFileUrl(brandId, item, source),
    thumbUrl: (source) => api.editThumbUrl(brandId, item, source),
    name: (source) => {
      if (source === "logo") return "Logo marki";
      if (source === "music") return "Muzyka Załogi";
      const [kind, number] = source.split(":");
      if (kind === "scene") return `Scena ${Number(number) + 1}`;
      return assets?.find((asset) => asset.id === Number(number))?.filename ?? "Materiał";
    },
  }), [pictures, sources, assets, brandId, item]);

  const cut = () => change(split(edit, selection, player.time, opened.words));
  const drop = () => { change(remove(edit, selection)); select(null); };

  async function useAsClip(source: string) {
    const selected = selection?.kind === "clip" ? edit.clips.find((clip) => clip.id === selection.id) : undefined;
    if (replacing && selected) {
      change(setClip(edit, selected.id, { source, start: 0, volume: 0, zoom: 1, x: 0.5, y: 0.5 }));
      setReplacing(false);
      return;
    }
    const info = sources[source] ?? await api.editSource(brandId, item, source);
    const clip = newClip(source, Math.min(info.duration ?? 3, 5));
    const index = clipAt(edit.clips, player.time) + 1;
    const next = insertClip(edit, clip, index);
    change(next);
    select({ kind: "clip", id: clip.id });
    player.seek(startsOf(next.clips)[clip.id]);
  }

  async function addLayer(wanted: Pick<EditLayer, "kind"> & Partial<EditLayer>) {
    const at = Math.min(player.time, Math.max(total - 1, 0));
    const info = wanted.source ? sources[wanted.source] ?? await api.editSource(brandId, item, wanted.source) : null;
    const layer = newLayer(edit, at, { length: round(Math.max(Math.min(info?.duration ?? 3, 5, total - at), 0.2)), ...wanted });
    change({ ...edit, layers: [...edit.layers, layer] });
    select({ kind: "layer", id: layer.id });
    player.seek(at + Math.min(0.5, (layer.length ?? 1) / 2)); // warstwa już widoczna, po efekcie wejścia
  }

  async function render() {
    player.pause();
    setFile({ status: "making", error: "", version: "" });
    try {
      await save();
      await api.renderEdit(brandId, item);
    } catch (e) {
      setFile({ status: "idle", error: (e as Error).message, version: "" });
    }
  }

  const making = file.status === "making";
  useEffect(() => {
    if (!making) return;
    const timer = window.setInterval(async () => {
      const video = (await api.production(brandId).catch(() => null))?.items.find((one) => one.id === item)?.video;
      if (video?.status === "failed") setFile({ status: "idle", error: video.error, version: "" });
      if (video?.status === "done" && video.edit_ready) setFile({ status: "done", error: "", version: video.updated_at });
    }, 2000);
    return () => window.clearInterval(timer);
  }, [making, brandId, item]);

  async function toCrew() {
    try {
      await work.discard();
      await api.dropEdit(brandId, item);
      await onReset();
    } catch (e) {
      setFile({ status: "idle", error: (e as Error).message, version: "" });
    }
  }

  useEffect(() => {
    if (making) return;
    const press = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement;
      if (target.closest("input:not([type=range]), textarea, select, dialog")) return;
      const undoing = (event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "z";
      if (undoing && !event.shiftKey) undo();
      else if ((undoing && event.shiftKey) || ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "y")) redo();
      else if (event.ctrlKey || event.metaKey || event.altKey) return;
      else if (event.key === " " && !target.closest("button:not(.item), a")) player.toggle();
      else if (event.key === "Delete" || event.key === "Backspace") drop();
      else if (event.key.toLowerCase() === "s") cut();
      else return;
      event.preventDefault();
    };
    window.addEventListener("keydown", press);
    return () => window.removeEventListener("keydown", press);
  });

  const locked = making ? { inert: "" } : {}; // w trakcie montażu nie ma czego zmieniać: plik powstaje z zapisanej wersji
  const changed = opened.edited || work.touched;
  const note = making ? "Montuję plik…" : work.state === "waiting" ? "Zapisuję…" : work.state === "failed" ? "Nie zapisano"
    : file.status === "done" || (opened.ready && !work.touched) ? "Plik gotowy" : changed ? "Zapisane, plik jeszcze stary" : "Wersja Załogi";

  return (
    <FilesContext.Provider value={files}>
      <div className="editor">
        <EffectFilters effects={opened.presets.effects} />
        <header className="editor-head">
          <Link className="editor-back" to={back} aria-label="Wróć do projektu"><img src={logo} alt="DËNËGA" /></Link>
          <h1 className="clamp-1">{opened.title}</h1>
          <span className="muted small" role="status">{note}</span>
          <div className="row editor-tools">
            <Link className="button button-quiet" to={back}>Wróć do projektu</Link>
            {changed && !making && (
              <ConfirmButton label="Wersja Załogi" question="Odrzucić Twój montaż?" confirm="Tak, odrzuć" onConfirm={toCrew} />
            )}
            {file.status === "done" && work.state === "saved" && (
              <a className="button button-secondary" href={api.videoUrl(brandId, item, file.version, true)}>Pobierz MP4</a>
            )}
            <Button disabled={making || !changed} onClick={render}>{making ? "Montuję…" : "Zapisz nową wersję"}</Button>
          </div>
        </header>
        <div className="editor-errors">
          {[file.error, work.error, sourceError, media.error].filter(Boolean).map((message) => <ErrorNotice key={message} message={message} />)}
        </div>
        <aside className="editor-side" {...locked} aria-label="Dodaj">
          <AddPanel brandId={brandId} opened={opened} edit={edit} assets={assets ?? []} accept={media.data?.accept ?? []} replacing={replacing}
            onCancelReplace={() => setReplacing(false)} onUploaded={media.reload} onChange={change}
            onClip={(source) => { useAsClip(source).catch((e: Error) => setFile({ ...file, error: e.message })); }}
            onLayer={(layer) => { addLayer(layer).catch((e: Error) => setFile({ ...file, error: e.message })); }} />
        </aside>
        <main className="editor-stage" {...locked}>
          <Stage opened={opened} edit={edit} captions={captions} player={player} selection={selection} onSelect={select}
            onLayer={(id, layer, drag) => change(setLayer(edit, id, layer), drag)} />
        </main>
        <aside className="editor-side editor-settings" {...locked} aria-label="Ustawienia">
          <Inspector opened={opened} edit={edit} selection={selection} onChange={change} onReplace={() => setReplacing(true)} />
        </aside>
        <section className="editor-timeline" {...locked} aria-label="Oś czasu">
          <div className="editor-bar">
            <PlayButton player={player} total={total} />
            <CutButton player={player} edit={edit} selection={selection} onCut={cut} />
            <IconButton icon="trash" label="Usuń zaznaczone (Delete)" onClick={drop}
              disabled={!selection || (selection.kind === "clip" && edit.clips.length === 1)} />
            <IconButton icon="undo" label="Cofnij (Ctrl Z)" disabled={!work.canUndo} onClick={undo} />
            <IconButton icon="undo" className="mirrored" label="Ponów (Ctrl Shift Z)" disabled={!work.canRedo} onClick={redo} />
            <Hint>
              <p>Spacja odtwarza, S przecina, Delete usuwa, Ctrl Z cofa. Strzałki przesuwają zaznaczone.</p>
              <p>Z ujęciem znikają i przesuwają się jego lektor, napisy i warstwy. Zdanie lektora przecina się między słowami.</p>
            </Hint>
            <span className="muted small editor-free">Zmiany nic nie kosztują.</span>
            <label className="editor-zoom">
              <span className="small muted">Skala osi</span>
              <input type="range" min={1} max={12} step={0.5} value={zoom} onChange={(e) => setZoom(Number(e.target.value))} />
            </label>
          </div>
          <Timeline edit={edit} words={opened.words} player={player} selection={selection} zoom={zoom} onSelect={select} onChange={change} />
        </section>
      </div>
    </FilesContext.Provider>
  );
}

function PlayButton({ player, total }: { player: Player; total: number }) {
  const playing = usePlayer(player, (one) => one.playing);
  const time = usePlayer(player, (one) => clock(one.time));
  return (
    <>
      <button type="button" className="play-button" aria-label={playing ? "Zatrzymaj (spacja)" : "Odtwórz (spacja)"} onClick={() => player.toggle()}>
        <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor" aria-hidden><path d={playing ? "M6 4h4v16H6zM14 4h4v16h-4z" : "M7 4v16l13-8z"} /></svg>
      </button>
      <span className="editor-time">{time} / {clock(total)}</span>
    </>
  );
}

function CutButton({ player, edit, selection, onCut }: { player: Player; edit: VideoEdit; selection: Selection; onCut: () => void }) {
  const possible = usePlayer(player, (one) => splitable(edit, selection, one.time));
  return <IconButton icon="cut" label="Przetnij w miejscu głowicy (S)" disabled={!possible} onClick={onCut} />;
}

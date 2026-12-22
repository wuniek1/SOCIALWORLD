import { useRef, useState } from "react";
import { api } from "../api";
import type { ProductionItem, Recording } from "../types";
import { useLoad } from "../useLoad";
import { Button, Drawer, ErrorNotice, Hint } from "./ui";

const seconds = (value: number) => `${value.toFixed(1).replace(".", ",")} s`;

/** Własne nagrania w scenach rolki: przed zleceniem oszczędzają klip AI, a w gotowej rolce montują się od nowa bez kosztów. */
export function OwnRecordings({ brandId, item, act }: {
  brandId: string; item: ProductionItem; act: (action: () => Promise<unknown>) => Promise<void>;
}) {
  const [scene, setScene] = useState<number | null>(null);
  const planned = item.video?.scenes ?? [];
  const chosen = (index: number) => (planned.length > 0 ? planned[index]?.recording : item.recordings?.[index]) ?? null;

  return (
    <div className="own-recordings">
      <div className="title-row">
        <h4>Własne nagrania</h4>
        <Hint>
          <p>Wstaw film z Materiałów zamiast klipu AI i wskaż początek i koniec. Z oryginalnym dźwiękiem słychać w tej scenie
            nagranie, a lektor milczy. Napisy powstają tylko ze słów lektora.</p>
          <p>Używaj nagrań własnych albo takich, na które masz zgodę lub licencję.</p>
        </Hint>
      </div>
      <ul className="row-list">
        {item.content.script.map((part, index) => {
          const recording = chosen(index);
          return (
            <li key={index}>
              <span className="row-main">
                <span className="clamp-1">Scena {index + 1}: {part.voice || part.visual}</span>
                {recording && (
                  <span className="muted small">
                    Nagranie od {seconds(recording.start)} do {seconds(recording.end)}, {recording.sound ? "oryginalny dźwięk" : "z lektorem"}
                  </span>
                )}
              </span>
              <Button variant="quiet" onClick={() => setScene(index)}>{recording ? "Zmień" : "Wstaw nagranie"}</Button>
              {recording && (
                <Button variant="quiet" onClick={() => act(() => api.dropRecording(brandId, item.id, index))}>Zdejmij</Button>
              )}
            </li>
          );
        })}
      </ul>
      {scene !== null && (
        <Picker brandId={brandId} scene={scene} value={chosen(scene)} onClose={() => setScene(null)}
          onSave={async (recording) => {
            await api.useRecording(brandId, item.id, scene, recording);
            setScene(null);
            await act(async () => undefined);
          }} />
      )}
    </div>
  );
}

function Picker({ brandId, scene, value, onClose, onSave }: {
  brandId: string; scene: number; value: Recording | null; onClose: () => void; onSave: (recording: Recording) => Promise<void>;
}) {
  const player = useRef<HTMLVideoElement>(null);
  const { data, error: loadError } = useLoad(() => api.media(brandId, "video", ""), [brandId]);
  const [asset, setAsset] = useState<number | null>(value?.asset_id ?? null);
  const [start, setStart] = useState(value?.start ?? 0);
  const [end, setEnd] = useState(value?.end ?? 0);
  const [sound, setSound] = useState(value?.sound ?? true);
  const [playable, setPlayable] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const moment = () => Math.round((player.current?.currentTime ?? 0) * 10) / 10;

  function choose(id: number) {
    setAsset(id || null);
    setPlayable(true);
    setStart(0);
    setEnd(0);
  }

  async function save() {
    if (asset === null) return;
    setBusy(true);
    setError("");
    try {
      await onSave({ asset_id: asset, start, end, sound });
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  return (
    <Drawer label="Własne nagranie" title={`Własne nagranie, scena ${scene + 1}`} onClose={onClose} footer={(
      <Button disabled={busy || asset === null || end <= start} onClick={save}>{busy ? "Zapisuję…" : "Użyj tego fragmentu"}</Button>
    )}>
      {(loadError || error) && <ErrorNotice message={loadError || error} />}
      {data?.assets.length === 0 && <p className="empty">Nie ma jeszcze filmów. Wgraj nagranie w Wave Studio, w zakładce Materiały.</p>}
      {data && data.assets.length > 0 && (
        <label className="field">
          <span className="field-label">Nagranie</span>
          <select value={asset ?? ""} onChange={(e) => choose(Number(e.target.value))}>
            <option value="">Wybierz film</option>
            {data.assets.map((film) => <option key={film.id} value={film.id}>{film.filename}</option>)}
          </select>
        </label>
      )}
      {asset !== null && (
        <>
          <video key={asset} ref={player} className="recording-player" controls playsInline preload="metadata"
            src={api.mediaUrl(brandId, asset)} onError={() => setPlayable(false)}
            onLoadedMetadata={(e) => { if (end === 0) setEnd(Math.floor(Math.min(e.currentTarget.duration, 60) * 10) / 10); }} />
          <p className="muted small">
            {playable ? "Zatrzymaj film we właściwym miejscu i ustaw początek, a potem koniec."
              : "Przeglądarka nie odtwarza tego formatu, ale montaż go użyje. Sprawdź sekundy w swoim odtwarzaczu i wpisz je niżej."}
            {" "}Fragment może mieć do 60 s.
          </p>
          <div className="recording-range">
            <Moment label="Początek (s)" value={start} onChange={setStart} onMark={() => setStart(moment())} />
            <Moment label="Koniec (s)" value={end} onChange={setEnd} onMark={() => setEnd(moment())} />
          </div>
          <label className="recording-sound">
            <input type="checkbox" checked={sound} onChange={(e) => setSound(e.target.checked)} /> Zostaw oryginalny dźwięk
          </label>
          <p className="muted small">
            {sound ? `Scena potrwa ${seconds(Math.max(end - start, 0))}, a lektor w niej milczy.`
              : "Lektor mówi dalej, a nagranie gra od wybranego początku tak długo jak jego zdanie."}
          </p>
        </>
      )}
    </Drawer>
  );
}

function Moment({ label, value, onChange, onMark }: {
  label: string; value: number; onChange: (value: number) => void; onMark: () => void;
}) {
  return (
    <div>
      <label className="field">
        <span className="field-label">{label}</span>
        <input type="number" min={0} step={0.1} value={value} onChange={(e) => onChange(Number(e.target.value))} />
      </label>
      <Button variant="secondary" onClick={onMark}>Ustaw z filmu</Button>
    </div>
  );
}

/** Co można dodać do rolki: materiały i ujęcia, teksty, muzyka. */
import { useRef, useState } from "react";
import { api } from "../api";
import { Button, ErrorNotice, Tabs, Toggle } from "../components/ui";
import type { EditLayer, MediaAsset, OpenedEdit, VideoEdit } from "../types";
import { Choice, Slider } from "./Inspector";
import { useFiles } from "./player";

const TABS = [["media", "Materiały"], ["text", "Tekst"], ["sound", "Dźwięk"]] as const;
const TEXTS: [string, string, Partial<EditLayer>][] = [
  ["Nagłówek", "Duży, z podkreśleniem w kolorze marki", { look: "hook", size: 0.08, y: 0.22 }],
  ["Tekst", "Z obrysem, czytelny na każdym tle", { look: "outline", size: 0.06 }],
  ["Podpis na tle", "Na przykład nazwisko albo źródło", { look: "panel", size: 0.042, y: 0.7 }],
];

type Props = {
  brandId: string; opened: OpenedEdit; edit: VideoEdit; assets: MediaAsset[]; accept: string[]; replacing: boolean;
  onCancelReplace: () => void; onUploaded: () => Promise<void>;
  onClip: (source: string) => void; onLayer: (layer: Pick<EditLayer, "kind"> & Partial<EditLayer>) => void;
  onChange: (edit: VideoEdit, group?: string) => void;
};

export function AddPanel({ brandId, opened, edit, assets, accept, replacing, onCancelReplace, onUploaded, onClip, onLayer, onChange }: Props) {
  const files = useFiles();
  const [tab, setTab] = useState<(typeof TABS)[number][0]>("media");
  const [as, setAs] = useState<"layer" | "clip">("layer");
  const input = useRef<HTMLInputElement>(null);
  const [upload, setUpload] = useState({ share: -1, error: "" });
  const pictures = assets.filter((asset) => asset.kind === "image" || asset.kind === "video");
  const tracks = [
    { key: "", name: "Bez muzyki" }, ...(opened.music ? [{ key: "music", name: "Muzyka Załogi" }] : []),
    ...assets.filter((asset) => asset.kind === "audio").map((asset) => ({ key: `material:${asset.id}`, name: asset.filename })),
  ];

  async function send(list: File[]) {
    setUpload({ share: 0, error: "" });
    try {
      for (const file of list) await api.uploadMedia(brandId, file, (share) => setUpload({ share, error: "" }));
      await onUploaded();
      setUpload({ share: -1, error: "" });
    } catch (e) {
      setUpload({ share: -1, error: (e as Error).message });
    }
  }

  const clips = replacing || as === "clip";
  const tile = (source: string, kind: "image" | "video") => (
    <li key={source}>
      <button type="button" className="add-tile" title={files.name(source)} aria-label={`${replacing ? "Zamień na" : "Dodaj"}: ${files.name(source)}`}
        onClick={() => (clips ? onClip(source) : onLayer({ kind, source, width: source === "logo" ? 0.3 : 0.5 }))}>
        <span className="add-picture"><img src={files.thumbUrl(source)} alt="" loading="lazy" />{kind === "video" && <i aria-hidden>▶</i>}</span>
        <span className="clamp-1">{files.name(source)}</span>
      </button>
    </li>
  );

  return (
    <>
      {replacing ? (
        <div className="highlight">
          <p><strong>Wybierz nowe ujęcie.</strong> Długość, lektor i napisy zostaną.</p>
          <Button variant="secondary" onClick={onCancelReplace}>Anuluj</Button>
        </div>
      ) : <Tabs label="Dodaj" tabs={TABS} value={tab} onChange={setTab} />}

      {(replacing || tab === "media") && (
        <>
          {!replacing && (
            <div className="segmented" role="group" aria-label="Jak dodać materiał">
              <button type="button" aria-pressed={as === "layer"} onClick={() => setAs("layer")}>Na wierzch</button>
              <button type="button" aria-pressed={as === "clip"} onClick={() => setAs("clip")}>Jako nowe ujęcie</button>
            </div>
          )}
          <ul className="add-grid">
            {!clips && opened.logo && tile("logo", "image")}
            {pictures.map((asset) => tile(`material:${asset.id}`, asset.kind as "image" | "video"))}
          </ul>
          {pictures.length === 0 && <p className="muted small">Nie ma jeszcze zdjęć ani filmów. Dodaj pierwsze z dysku.</p>}
          <input ref={input} type="file" multiple hidden accept={accept.join(",")}
            onChange={(e) => { const list = [...(e.target.files ?? [])]; e.target.value = ""; if (list.length) send(list); }} />
          <Button variant="secondary" disabled={upload.share >= 0} onClick={() => input.current?.click()}>
            {upload.share >= 0 ? `Wgrywam… ${Math.round(upload.share * 100)}%` : "Dodaj z dysku"}
          </Button>
          {upload.error && <ErrorNotice message={upload.error} />}
          {clips && (
            <>
              <h3 className="section-title">Ujęcia Załogi</h3>
              <ul className="add-grid">{Array.from({ length: opened.scenes }, (_, index) => tile(`scene:${index}`, "video"))}</ul>
            </>
          )}
        </>
      )}

      {!replacing && tab === "text" && (
        <>
          <ul className="add-texts">
            {TEXTS.map(([name, detail, layer]) => (
              <li key={name}>
                <button type="button" className="tile" onClick={() => onLayer({ kind: "text", text: name, width: 0.86, ...layer })}>
                  <strong>{name}</strong><span className="muted small">{detail}</span>
                </button>
              </li>
            ))}
          </ul>
          <div className="section-head"><h3>Napisy ze słów lektora</h3>
            <Toggle label="Napisy" checked={edit.captions.on} onChange={(on) => onChange({ ...edit, captions: { ...edit.captions, on } })} />
          </div>
          {edit.captions.on && (
            <Choice label="Styl napisów" options={opened.presets.caption_styles} value={edit.captions.style}
              onChange={(style) => onChange({ ...edit, captions: { ...edit.captions, style } })} />
          )}
        </>
      )}

      {!replacing && tab === "sound" && (
        <>
          <Slider label="Głośność lektora" value={edit.voice_volume} high={2}
            onChange={(voice_volume) => onChange({ ...edit, voice_volume }, "voice-volume")} />
          <label className="field">
            <span className="field-label">Muzyka</span>
            <span className="field-hint">Własny utwór wgrasz w zakładce Materiały.</span>
            <select value={edit.music.source} onChange={(e) => onChange({ ...edit, music: { ...edit.music, source: e.target.value } })}>
              {tracks.map(({ key, name }) => <option key={key} value={key}>{name}</option>)}
            </select>
          </label>
          {edit.music.source && (
            <Slider label="Głośność muzyki" value={edit.music.volume} onChange={(volume) => onChange({ ...edit, music: { ...edit.music, volume } }, "music-volume")} />
          )}
          <p className="muted small">Dźwięk nagrania ustawisz po kliknięciu jego ujęcia. Gotowy plik ma wyrównaną głośność całości.</p>
        </>
      )}
    </>
  );
}

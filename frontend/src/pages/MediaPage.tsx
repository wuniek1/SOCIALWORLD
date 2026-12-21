import { useEffect, useRef, useState, type DragEvent, type FormEvent } from "react";
import { useOutletContext } from "react-router-dom";
import { api } from "../api";
import type { BrandContext } from "../components/Layout";
import { Button, ErrorNotice, Field, Loading, PageHeader } from "../components/ui";
import { formatBytes, formatDate } from "../format";
import { useLoad } from "../useLoad";
import type { MediaAsset, MediaKind, MediaLibrary } from "../types";

const KIND_ICONS: Record<MediaKind, string> = { image: "▧", video: "▶", audio: "♪", document: "▤" };
type Upload = { key: string; name: string; share: number; error: string; done: boolean };

export function MediaPage() {
  const { brand } = useOutletContext<BrandContext>();
  const [kind, setKind] = useState<MediaKind | "">("");
  const [typed, setTyped] = useState("");
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<number | null>(null);
  const { data, error, reload } = useLoad(() => api.media(brand.id, kind, query), [brand.id, kind, query]);
  const shown = useRef<MediaLibrary | null>(null);
  if (data) shown.current = data;
  const library = shown.current;

  useEffect(() => {
    const timer = setTimeout(() => setQuery(typed.trim()), 300);
    return () => clearTimeout(timer);
  }, [typed]);

  if (error) return <ErrorNotice message={error} />;
  if (!library) return <Loading />;
  const asset = library.assets.find((item) => item.id === selected);
  const filtered = kind !== "" || query !== "";

  return (
    <>
      <PageHeader title="Materiały"
        lead="Twoje nagrania, zdjęcia, audio i dokumenty w jednym miejscu. Z tej biblioteki skorzysta Produkcja." />
      <UploadZone brandId={brand.id} accept={library.accept} onUploaded={reload} />

      <div className="media-toolbar">
        <label className="field">
          <span className="field-label">Rodzaj</span>
          <select value={kind} onChange={(e) => setKind(e.target.value as MediaKind | "")}>
            <option value="">Wszystkie ({library.kinds.reduce((sum, k) => sum + k.count, 0)})</option>
            {library.kinds.map((k) => <option key={k.key} value={k.key}>{k.name} ({k.count})</option>)}
          </select>
        </label>
        <Field label="Szukaj" value={typed} onChange={setTyped} placeholder="nazwa, opis albo tag" />
        <p className="muted media-space">
          Biblioteka: {formatBytes(library.total_size)} · wolne na dysku: {formatBytes(library.free_space)}
        </p>
      </div>

      {library.assets.length === 0 ? (
        <p className="muted">{filtered ? "Nic nie pasuje do filtra." : "Biblioteka jest pusta. Dodaj pierwsze pliki powyżej."}</p>
      ) : (
        <ul className="media-grid">
          {library.assets.map((item) => (
            <li key={item.id}>
              <button type="button" className="media-tile" onClick={() => setSelected(item.id)}
                aria-label={`Otwórz ${item.filename}`}>
                <Preview brandId={brand.id} asset={item} small />
                <span className="media-name">{item.filename}</span>
                <span className="muted">{formatBytes(item.size)} · {formatDate(item.created_at)}</span>
                {item.tags.length > 0 && <span className="tags">{item.tags.map((t) => <span key={t}>#{t}</span>)}</span>}
              </button>
            </li>
          ))}
        </ul>
      )}

      {asset && (
        <AssetDialog brandId={brand.id} asset={asset} onClose={() => setSelected(null)}
          onChanged={async () => { await reload(); }} onDeleted={async () => { setSelected(null); await reload(); }} />
      )}
    </>
  );
}

function UploadZone({ brandId, accept, onUploaded }: { brandId: string; accept: string[]; onUploaded: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [uploads, setUploads] = useState<Upload[]>([]);
  const [over, setOver] = useState(false);
  const busy = uploads.some((u) => !u.done && !u.error);

  const patch = (key: string, change: Partial<Upload>) =>
    setUploads((list) => list.map((u) => (u.key === key ? { ...u, ...change } : u)));

  async function send(files: File[]) {
    const batch = files.map((file, i) => ({ file, key: `${Date.now()}-${i}-${file.name}` }));
    setUploads((list) => [
      ...list.filter((u) => !u.done),
      ...batch.map(({ file, key }) => ({ key, name: file.name, share: 0, error: "", done: false })),
    ]);
    for (const { file, key } of batch) {
      try {
        await api.uploadMedia(brandId, file, (share) => patch(key, { share }));
        patch(key, { share: 1, done: true });
        onUploaded();
      } catch (e) {
        patch(key, { error: (e as Error).message });
      }
    }
  }

  function drop(event: DragEvent) {
    event.preventDefault();
    setOver(false);
    if (event.dataTransfer.files.length) send([...event.dataTransfer.files]);
  }

  return (
    <section className={`card upload-zone${over ? " upload-over" : ""}`}
      onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={drop}>
      <p><strong>Przeciągnij tu pliki</strong> albo wybierz je z dysku. Możesz dodać wiele naraz, do 4 GB każdy.</p>
      <p className="muted">Obsługiwane: {accept.map((s) => s.slice(1).toUpperCase()).join(", ")}.</p>
      <input ref={input} type="file" multiple hidden accept={accept.join(",")}
        onChange={(e) => { const files = [...(e.target.files ?? [])]; e.target.value = ""; if (files.length) send(files); }} />
      <Button onClick={() => input.current?.click()}>{busy ? "Dodaj kolejne pliki" : "Wybierz pliki"}</Button>
      {uploads.length > 0 && (
        <ul className="upload-list">
          {uploads.map((u) => (
            <li key={u.key}>
              <span className="media-name">{u.name}</span>
              {u.error ? <span className="status-error">{u.error}</span> : u.done ? <span className="status-ok">Dodano</span> : (
                <span className="meter" role="progressbar" aria-label={`Wgrywanie ${u.name}`}
                  aria-valuenow={Math.round(u.share * 100)} aria-valuemin={0} aria-valuemax={100}>
                  <span style={{ width: `${u.share * 100}%` }} />
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function Preview({ brandId, asset, small = false }: { brandId: string; asset: MediaAsset; small?: boolean }) {
  const source = api.mediaUrl(brandId, asset.id);
  if (asset.kind === "image") {
    return <img className="media-preview" src={small ? api.mediaThumbUrl(brandId, asset.id) : source} alt={asset.description || asset.filename} />;
  }
  if (!small && asset.kind === "video") return <video className="media-preview" src={source} controls preload="metadata" />;
  if (!small && asset.kind === "audio") return <audio src={source} controls preload="metadata" />;
  return <span className="media-preview media-icon" aria-hidden>{KIND_ICONS[asset.kind]}</span>;
}

type DialogProps = {
  brandId: string;
  asset: MediaAsset;
  onClose: () => void;
  onChanged: () => Promise<void>;
  onDeleted: () => Promise<void>;
};

function AssetDialog({ brandId, asset, onClose, onChanged, onDeleted }: DialogProps) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [description, setDescription] = useState(asset.description);
  const [tags, setTags] = useState(asset.tags.join(", "));
  const [confirming, setConfirming] = useState(false);
  const [message, setMessage] = useState({ text: "", error: false });

  useEffect(() => {
    dialog.current?.showModal();
  }, []);

  async function run(action: () => Promise<unknown>, done: string) {
    try {
      await action();
      setMessage({ text: done, error: false });
    } catch (e) {
      setMessage({ text: (e as Error).message, error: true });
    }
  }

  async function remove() {
    await api.deleteMedia(brandId, asset.id);
    await onDeleted();
  }

  function save(event: FormEvent) {
    event.preventDefault();
    run(async () => {
      const saved = await api.updateMedia(brandId, asset.id, { description, tags: tags.split(",") });
      setDescription(saved.description);
      setTags(saved.tags.join(", "));
      await onChanged();
    }, "Zapisano");
  }

  return (
    <dialog ref={dialog} className="media-dialog" onClose={onClose} aria-label={asset.filename}>
      <header className="section-head">
        <h2>{asset.filename}</h2>
        <Button variant="quiet" onClick={() => dialog.current?.close()}>Zamknij</Button>
      </header>
      <Preview brandId={brandId} asset={asset} />
      <p className="muted">
        {formatBytes(asset.size)}
        {asset.width && asset.height ? ` · ${asset.width}×${asset.height} px` : ""} · dodano {formatDate(asset.created_at)}
      </p>
      <form onSubmit={save}>
        <Field label="Opis" multiline value={description} onChange={setDescription} maxLength={1000}
          hint="Co jest na materiale i do czego się nada. Agenci produkcji przeczytają ten opis." />
        <Field label="Tagi" value={tags} onChange={setTags} hint="Oddziel przecinkami, np. kawa, zaplecze, lato."
          placeholder="kawa, zaplecze" />
        <div className="row">
          <Button type="submit">Zapisz opis i tagi</Button>
          <a className="button button-secondary" href={api.mediaUrl(brandId, asset.id, true)}>Pobierz</a>
          {confirming ? (
            <>
              <span>Usunąć plik na stałe?</span>
              <Button variant="secondary" onClick={() => run(remove, "")}>Tak, usuń</Button>
              <Button variant="quiet" onClick={() => setConfirming(false)}>Nie</Button>
            </>
          ) : <Button variant="quiet" onClick={() => setConfirming(true)}>Usuń</Button>}
        </div>
        {message.text && <p className={message.error ? "status-error" : "status-ok"} role="status">{message.text}</p>}
      </form>
    </dialog>
  );
}

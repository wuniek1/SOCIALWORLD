import { useRef, useState } from "react";
import { api } from "../api";
import { useLoad } from "../useLoad";
import { Button, Drawer, ErrorNotice, Hint } from "./ui";

const MAX_SUBJECTS = 4;

/** Zdjęcia produktu, osoby albo miejsca, które grafiki i rolka mają zachować. Pochodzą z Materiałów marki. */
export function SubjectPhotos({ brandId, chosen, onChoose }: {
  brandId: string; chosen: number[]; onChoose: (assets: number[]) => Promise<void>;
}) {
  const [picked, setPicked] = useState<number[] | null>(null);

  return (
    <section className="card">
      <div className="section-head">
        <div className="title-row">
          <h3>Zdjęcia do zachowania</h3>
          <Hint>
            <p>Produkt, osoba albo miejsce, które mają wyglądać jak naprawdę. Agent i generator zobaczą te zdjęcia, a scenę
              i światło zbudują od nowa. Wystarczy sam trudny detal, na przykład wzór albo zapięcie.</p>
            <p>Zdjęcia trafią do Claude i OpenAI, a gotowe kadry rolki także do Higgsfield. Osoba na zdjęciu powinna
              zgodzić się na użycie wizerunku.</p>
          </Hint>
        </div>
        <Button variant="secondary" onClick={() => setPicked(chosen)}>{chosen.length ? "Zmień zdjęcia" : "Wybierz zdjęcia"}</Button>
      </div>
      {chosen.length > 0
        ? <ul className="subject-list">{chosen.map((id) => <li key={id}><img src={api.mediaThumbUrl(brandId, id)} alt="" /></li>)}</ul>
        : <p className="muted">Bez zdjęć generator wymyśli wygląd z opisu.</p>}
      {picked && (
        <Picker brandId={brandId} picked={picked} onPick={setPicked} onClose={() => setPicked(null)}
          onSave={async () => { await onChoose(picked); setPicked(null); }} />
      )}
    </section>
  );
}

function Picker({ brandId, picked, onPick, onClose, onSave }: {
  brandId: string; picked: number[]; onPick: (assets: number[]) => void; onClose: () => void; onSave: () => Promise<void>;
}) {
  const input = useRef<HTMLInputElement>(null);
  const { data, error: loadError, reload } = useLoad(() => api.media(brandId, "image", ""), [brandId]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const toggle = (id: number) => onPick(picked.includes(id) ? picked.filter((other) => other !== id) : [...picked, id]);

  async function upload(files: File[]) {
    setBusy(true);
    setError("");
    const added: number[] = [];
    try {
      for (const file of files) added.push((await api.uploadMedia(brandId, file, () => {})).id);
    } catch (e) {
      setError((e as Error).message);
    }
    onPick([...picked, ...added].slice(0, MAX_SUBJECTS));
    await reload();
    setBusy(false);
    if (input.current) input.current.value = "";
  }

  return (
    <Drawer title="Zdjęcia do zachowania" label="Wybór zdjęć do zachowania" onClose={onClose} footer={(
      <div className="row">
        <Button disabled={busy} onClick={onSave}>Zapisz ({picked.length} z {MAX_SUBJECTS})</Button>
        <Button variant="secondary" disabled={busy} onClick={() => input.current?.click()}>{busy ? "Wgrywam…" : "Dodaj z dysku"}</Button>
      </div>
    )}>
      <input ref={input} type="file" accept="image/png,image/jpeg,image/webp" multiple hidden
        onChange={(e) => upload(Array.from(e.target.files ?? []))} />
      {(error || loadError) && <ErrorNotice message={error || loadError} />}
      {data?.assets.length === 0 && <p className="muted">W Materiałach nie ma jeszcze zdjęć. Dodaj pierwsze z dysku.</p>}
      <div className="style-choices">
        {data?.assets.map((asset) => {
          const on = picked.includes(asset.id);
          return (
            <button key={asset.id} type="button" aria-pressed={on} disabled={!on && picked.length >= MAX_SUBJECTS}
              className={`style-choice subject-choice${on ? " style-choice-on" : ""}`} onClick={() => toggle(asset.id)}>
              <img src={api.mediaThumbUrl(brandId, asset.id)} alt="" />
              <span>{on ? "✓ " : ""}{asset.description || asset.filename}</span>
            </button>
          );
        })}
      </div>
    </Drawer>
  );
}

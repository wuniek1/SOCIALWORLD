import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { nameOf, useCatalog } from "../catalog";
import { Button, ErrorNotice, Field, PageHeader } from "../components/ui";
import { useLoad } from "../useLoad";
import type { ImportResult, TransferPreview } from "../types";

export function TransferPage() {
  const [result, setResult] = useState<ImportResult | null>(null);

  if (result) return <Done result={result} />;
  return (
    <>
      <PageHeader title="Przenieś markę"
        lead="Masz już markę w innym miejscu? Przenieś ją, zamiast zakładać od nowa. Studio zawsze tworzy nową markę i niczego nie nadpisuje." />
      <FromOtherAi onCreated={setResult} />
      <FromFile onCreated={setResult} />
    </>
  );
}

function Done({ result }: { result: ImportResult }) {
  return (
    <section className="card">
      <h2>Marka „{result.name}” jest gotowa</h2>
      {result.notes.length > 0 ? (
        <>
          <p>Kilku rzeczy nie dało się przenieść wprost. Sprawdź je po otwarciu marki:</p>
          <ul>{result.notes.map((note) => <li key={note}>{note}</li>)}</ul>
        </>
      ) : <p>Wszystko przeniesione.</p>}
      <Link to={`/marka/${result.brand_id}/marka`} className="button button-primary">Otwórz markę</Link>
    </section>
  );
}

function FromOtherAi({ onCreated }: { onCreated: (result: ImportResult) => void }) {
  const { data: prompt, error: promptError } = useLoad(() => api.transferPrompt(), []);
  const [copied, setCopied] = useState(false);
  const [showPrompt, setShowPrompt] = useState(false);
  const [answer, setAnswer] = useState("");
  const [preview, setPreview] = useState<TransferPreview | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function copy() {
    if (!prompt) return;
    try {
      await navigator.clipboard.writeText(prompt.prompt);
      setCopied(true);
    } catch {
      setShowPrompt(true);
      setError("Przeglądarka nie pozwoliła skopiować. Zaznacz polecenie poniżej i skopiuj je ręcznie (Ctrl+C).");
    }
  }

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card transfer">
      <h2>Z ChatGPT, Claude albo innego AI</h2>
      <p>Twój projekt w innym AI zna rozmowy, pliki i ustalenia. Poprosimy go, żeby opisał markę w formacie Studio.</p>
      <ol className="transfer-steps">
        <li>
          <strong>Skopiuj polecenie</strong> i wklej je w rozmowie w swoim projekcie (np. w projekcie ChatGPT lub Claude).
          <div className="row">
            <Button variant="secondary" onClick={copy} disabled={!prompt}>{copied ? "Skopiowano ✓" : "Kopiuj polecenie"}</Button>
          </div>
          {promptError && <ErrorNotice message={promptError} />}
          {prompt && (
            <details open={showPrompt} onToggle={(e) => setShowPrompt(e.currentTarget.open)}>
              <summary>Pokaż polecenie</summary>
              <pre className="prompt-box">{prompt.prompt}</pre>
            </details>
          )}
        </li>
        <li>
          <strong>Wklej odpowiedź</strong> tutaj, w całości. Studio sprawdzi ją i pokaże, co przeniesie.
          <Field label="Odpowiedź AI" multiline value={answer} maxLength={200000}
            onChange={(value) => { setAnswer(value); setPreview(null); }} placeholder='{"format": "ai-brand-studio/brand", …}' />
          <Button disabled={busy || answer.trim().length < 2}
            onClick={() => run(async () => setPreview(await api.previewTransfer(answer)))}>
            {busy && !preview ? "Sprawdzam…" : "Sprawdź odpowiedź"}
          </Button>
        </li>
      </ol>
      {error && <ErrorNotice message={error} />}
      {preview && (
        <PreviewCard preview={preview} busy={busy}
          onCreate={() => run(async () => onCreated(await api.transfer(answer)))} />
      )}
    </section>
  );
}

function rules(count: number): string {
  const few = count % 10 >= 2 && count % 10 <= 4 && (count % 100 < 12 || count % 100 > 14);
  return `${count} ${count === 1 ? "zasada" : few ? "zasady" : "zasad"}`;
}

function PreviewCard({ preview, busy, onCreate }: { preview: TransferPreview; busy: boolean; onCreate: () => void }) {
  const catalog = useCatalog();
  const { brand, team, memory, channels, fonts } = preview.summary;
  const rows: [string, string][] = [
    ["Marka", brand.name],
    ["Czym się zajmuje", brand.niche],
    ["Odbiorcy", brand.audience || "—"],
    ["Ton", nameOf(catalog.tones, brand.tone)],
    ["Tworzy", brand.formats.map((key) => nameOf(catalog.formats, key)).join(", ")],
    ["Publikuje na", brand.platforms.map((key) => nameOf(catalog.platforms, key)).join(", ")],
    ["Zespół", team.length ? team.map((a) => a.name + (a.custom_instructions ? " (własne instrukcje)" : "")).join(", ")
      : "zespół startowy Studio"],
    ["Pamięć marki", memory.length ? rules(memory.length) : "—"],
    ["Konta", channels.length ? channels.map((c) => `${c.address} (${c.role === "own" ? "własne" : "konkurencja"})`).join(", ") : "—"],
    ["Fonty", fonts.join(", ") || "—"],
  ];
  return (
    <div className="transfer-preview">
      <h3>Co przeniesiemy</h3>
      <dl className="facts">
        {rows.map(([label, text]) => <div key={label}><dt>{label}</dt><dd className="pre">{text}</dd></div>)}
      </dl>
      {memory.length > 0 && (
        <details>
          <summary>Zasady w pamięci marki ({memory.length})</summary>
          <ul>{memory.map((text) => <li key={text}>{text}</li>)}</ul>
        </details>
      )}
      {preview.notes.length > 0 && (
        <div className="notice notice-warn">
          <p><strong>Uwagi</strong></p>
          <ul>{preview.notes.map((note) => <li key={note}>{note}</li>)}</ul>
        </div>
      )}
      <Button onClick={onCreate} disabled={busy}>{busy ? "Tworzę markę…" : "Utwórz markę"}</Button>
    </div>
  );
}

function FromFile({ onCreated }: { onCreated: (result: ImportResult) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [share, setShare] = useState<number | null>(null);
  const [error, setError] = useState("");

  async function send(file: File) {
    setError("");
    setShare(0);
    try {
      onCreated(await api.importBrand(file, setShare));
    } catch (e) {
      setError((e as Error).message);
      setShare(null);
    }
  }

  return (
    <section className="card">
      <h2>Z pliku AI Brand Studio</h2>
      <p>Plik ZIP zapisany przyciskiem „Zapisz kopię marki” na innym komputerze albo w innej wersji Studio.</p>
      <input ref={input} type="file" accept=".zip,application/zip" hidden
        onChange={(e) => { const file = e.target.files?.[0]; e.target.value = ""; if (file) send(file); }} />
      <Button variant="secondary" disabled={share !== null} onClick={() => input.current?.click()}>
        {share === null ? "Wybierz plik ZIP" : share < 1 ? `Wgrywam… ${Math.round(share * 100)}%` : "Tworzę markę…"}
      </Button>
      {error && <ErrorNotice message={error} />}
    </section>
  );
}

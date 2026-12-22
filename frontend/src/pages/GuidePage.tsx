import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api";
import { missingFor } from "../components/BrandSections";
import { ChannelsPart, ColorsPart, FontsPart, LogoPart, SourceDrawer, VoicePart, WordsPart, type Shown } from "../components/GuideParts";
import { Button, ConfirmButton, ErrorNotice, Loading, PageHeader, Sections, type Section } from "../components/ui";
import { formatBytes, formatUsd } from "../format";
import type { BrandGuide, GuideChoice, GuideFile, ImportResult } from "../types";
import { useLoad } from "../useLoad";

const POLL_MS = 2500;
const KINDS: Record<GuideFile["kind"], string> = { pdf: "PDF", image: "Obraz", svg: "SVG", font: "Font", text: "Dokument" };
type Part = "words" | "voice" | "colors" | "fonts" | "logos" | "channels";

/** Marka z gotowych materiałów: sprawdzenie plików, zgoda na koszt, zatwierdzenie odczytu i nowa marka. */
export function GuidePage() {
  const { guideId = "" } = useParams();
  const navigate = useNavigate();
  const { data: guide, setData, error, reload } = useLoad(() => api.guide(guideId), [guideId]);
  const [created, setCreated] = useState<ImportResult | null>(null);
  const working = guide?.status === "working";

  useEffect(() => {
    if (!working) return;
    const timer = setInterval(reload, POLL_MS);
    return () => clearInterval(timer);
  }, [working, reload]);

  if (created) return <Created result={created} />;
  if (error) return <><ErrorNotice message={error} /><Link to="/nowa-marka">Nowa marka</Link></>;
  if (!guide) return <Loading />;
  if (working) return <Working stage={guide.stage} />;
  const discard = async () => {
    await api.discardGuide(guide.id);
    navigate("/przenies");
  };
  return guide.findings && guide.choice && guide.status === "ready"
    ? <Review guide={guide} initial={guide.choice} onCreated={setCreated} onDiscard={discard} />
    : <Files guide={guide} onGuide={setData} onDiscard={discard} />;
}

function Working({ stage }: { stage: BrandGuide["stage"] }) {
  return (
    <section className="card working" aria-live="polite">
      <span className="working-mark" aria-hidden />
      <h1>{stage === "check" ? "Sprawdzamy pliki" : "Claude czyta materiały"}</h1>
      <p>{stage === "check" ? "Otwieramy każdy plik na tym komputerze. Bez kosztów."
        : "Szuka kolorów, fontów, logo, głosu i zakazów, a Studio sprawdza każdą rzecz w pliku. Duża księga marki zajmuje kilka minut."}</p>
      <p className="muted">Możesz zamknąć tę kartę. Materiały czekają w <Link to="/nowa-marka">Nowa marka</Link>.</p>
    </section>
  );
}

function Created({ result }: { result: ImportResult }) {
  return (
    <section className="card">
      <h1>Marka „{result.name}” jest gotowa</h1>
      {result.notes.length > 0 && <ul>{result.notes.map((note) => <li key={note}>{note}</li>)}</ul>}
      <p>Zatwierdzone zasady i zakazy są w pamięci marki, a logo, fonty i kolory w Brandingu.</p>
      <div className="row">
        <Link to={`/marka/${result.brand_id}/przyplyw`} className="button button-primary">Otwórz markę</Link>
        <Link to={`/marka/${result.brand_id}/branding`} className="button button-secondary">Zobacz Branding</Link>
      </div>
    </section>
  );
}

function detail(file: GuideFile): string {
  if (file.kind === "font") return `${file.family}, ${file.style}`;
  return [KINDS[file.kind], file.pages && file.pages > 1 ? `${file.pages} str.` : "", formatBytes(file.size)].filter(Boolean).join(" · ");
}

function Files({ guide, onGuide, onDiscard }: { guide: BrandGuide; onGuide: (guide: BrandGuide) => void; onDiscard: () => Promise<void> }) {
  const { data: integrations } = useLoad(() => api.integrations(), []);
  const [problem, setProblem] = useState("");
  const { estimate } = guide;
  const offline = integrations !== null && !integrations.some((item) => item.provider === "anthropic" && item.status === "connected");
  const run = (action: () => Promise<void>) => { setProblem(""); action().catch((e: Error) => setProblem(e.message)); };

  return (
    <>
      <PageHeader title="Materiały marki" lead="Sprawdziliśmy pliki na tym komputerze. Nic jeszcze nie kosztowało." />
      {(problem || guide.error) && <ErrorNotice message={problem || guide.error} />}
      {offline && <p className="notice notice-warn">Materiały czyta Claude. <Link to="/ustawienia">Podłącz Claude w Integracjach</Link> i wróć tutaj.</p>}
      {guide.files.length > 0 && (
        <ul className="row-list">
          {guide.files.map((file) => (
            <li key={file.id}><span className="row-main"><span>{file.name}</span><span className="muted small">{detail(file)}</span></span></li>
          ))}
        </ul>
      )}
      {guide.notes.length > 0 && (
        <div className="notice notice-info"><strong>Czego nie wzięliśmy</strong><ul>{guide.notes.map((note) => <li key={note}>{note}</li>)}</ul></div>
      )}
      {estimate && (
        <section className="card">
          <h2>Odczyt kosztuje około {estimate.low_usd.toLocaleString("pl-PL")}–{formatUsd(estimate.high_usd)}</h2>
          <p>Teksty i obrazy z tych plików wyślemy do Claude. Każdą odczytaną rzecz sprawdzisz przed utworzeniem marki.</p>
          {estimate.seen < estimate.pages && <p className="muted">Claude obejrzy {estimate.seen} z {estimate.pages} stron, najpierw skany i strony
            o logo, kolorach i głosie. Pozostałe przeczyta jako tekst.</p>}
          {estimate.pictures < estimate.all_pictures && <p className="muted">Z {estimate.all_pictures} obrazów obejrzy {estimate.pictures},
            zaczynając od logo.</p>}
          {estimate.cut_text && <p className="muted">Tekstu jest bardzo dużo, więc końcówka zostanie pominięta.</p>}
          <div className="row">
            <Button disabled={offline} onClick={() => run(async () => onGuide(await api.readGuide(guide.id)))}>
              {guide.status === "failed" ? "Odczytaj ponownie" : "Zgadzam się, odczytaj"}
            </Button>
            <ConfirmButton label="Usuń materiały" question="Usunąć te pliki ze Studia?" onConfirm={() => run(onDiscard)} />
          </div>
        </section>
      )}
      {!estimate && <Button variant="secondary" onClick={() => run(onDiscard)}>Dodaj inne pliki</Button>}
    </>
  );
}

function Review({ guide, initial, onCreated, onDiscard }: {
  guide: BrandGuide; initial: GuideChoice; onCreated: (result: ImportResult) => void; onDiscard: () => Promise<void>;
}) {
  const [choice, setChoice] = useState(initial);
  const [part, setPart] = useState<Part>("words");
  const [shown, setShown] = useState<Shown | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const findings = guide.findings!;
  const props = { guide, findings, choice, show: setShown, set: (change: Partial<GuideChoice>) => setChoice((current) => ({ ...current, ...change })) };
  const sections: Section<Part>[] = [
    { key: "words", name: "Nazwa i opis", detail: choice.brand.name || "brak nazwy" },
    { key: "voice", name: "Głos i zakazy", detail: `zasady: ${choice.rules.length}` },
    { key: "colors", name: "Kolory", detail: `w materiałach: ${findings.colors.length}` },
    { key: "fonts", name: "Fonty", detail: choice.heading.name || "nie wybrano" },
    { key: "logos", name: "Logo i obrazy", detail: `wersje: ${findings.logos.length}` },
    { key: "channels", name: "Kanały", detail: choice.brand.formats.length ? "ustawione" : "do ustawienia" },
  ];

  function open(next: Part) {
    setPart(next);
    api.keepGuideChoice(guide.id, choice).catch((e: Error) => setError(e.message));
  }

  async function create() {
    const missing: [Part, string][] = [
      ["words", missingFor("basics", choice.brand)],
      ["voice", choice.brand.tone ? "" : "Wybierz, jak brzmi marka. Materiały nie mówią tego wprost."],
      ["channels", missingFor("channels", choice.brand)],
    ];
    const first = missing.find(([, text]) => text);
    if (first) {
      setPart(first[0]);
      return setError(first[1]);
    }
    setBusy(true);
    setError("");
    try {
      onCreated(await api.createFromGuide(guide.id, choice));
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader title="Sprawdź, co odczytaliśmy"
        lead="Przy każdej rzeczy jest źródło: kliknij je, żeby zobaczyć stronę. Puste pole znaczy, że nie ma tego w materiałach." />
      {findings.conflicts.length > 0 && (
        <div className="notice notice-warn">
          <strong>Materiały mówią dwie różne rzeczy</strong>
          <ul>{findings.conflicts.map(({ topic, note }) => <li key={topic + note}><strong>{topic}:</strong> {note}</li>)}</ul>
        </div>
      )}
      <Sections label="Odczytane materiały" sections={sections} value={part} onChange={open}>
        {part === "words" && <WordsPart {...props} />}
        {part === "voice" && <VoicePart {...props} />}
        {part === "colors" && <ColorsPart {...props} />}
        {part === "fonts" && <FontsPart {...props} />}
        {part === "logos" && <LogoPart {...props} />}
        {part === "channels" && <ChannelsPart {...props} />}
      </Sections>
      {error && <ErrorNotice message={error} />}
      <div className="sticky-actions">
        <span className="muted small wizard-cost">Koszt odczytu: {formatUsd(guide.cost_usd)}</span>
        <ConfirmButton label="Porzuć" question="Usunąć odczyt i pliki?" onConfirm={() => { onDiscard().catch((e: Error) => setError(e.message)); }} />
        <Button disabled={busy} onClick={create}>{busy ? "Tworzę markę…" : `Utwórz markę ${choice.brand.name}`}</Button>
      </div>
      {shown && <SourceDrawer guide={guide} shown={shown} onClose={() => setShown(null)} />}
    </>
  );
}

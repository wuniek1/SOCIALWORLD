import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api";
import { useCatalog } from "../catalog";
import { missingFor } from "../components/BrandSections";
import { CrewStep, DirectionStep, LookStep, NameStep, WordsStep, keptCrew } from "../components/FirstWaveSteps";
import { LogoStudio } from "../components/LogoStudio";
import { Button, ChoiceGrid, ErrorNotice, Field, Loading } from "../components/ui";
import { formatUsd } from "../format";
import type { BrandChoice, BrandDraft, Brief, Crew, Direction, DraftStage } from "../types";
import { useLoad } from "../useLoad";

const EMPTY_BRIEF: Brief = { idea: "", audience: "", edge: "", name: "", feelings: [], market: "Polska", language: "pl" };
const POLL_MS = 2500;
const STEPS = [
  { title: "Wybierz kierunek", lead: "Trzy różne marki z tego samego pomysłu. Wszystko poprawisz w kolejnych krokach." },
  { title: "Nazwij markę", lead: "Powiedz ją na głos. Czy ktoś zapisze ją poprawnie po jednym usłyszeniu?" },
  { title: "Sprawdź opis i głos", lead: "Z tego korzysta każdy agent. Popraw wszystko, co nie brzmi jak Ty." },
  { title: "Dopracuj wygląd", lead: "Podgląd pokazuje prawdziwy układ grafiki, z Twoimi kolorami i fontem." },
  { title: "Wybierz logo", lead: "Znak do Twojej nazwy, w Twoich kolorach. Możesz też zostać przy samej nazwie." },
  { title: "Ustaw Załogę", lead: "Agenci, skille i odbiorcy pod tę markę. Odznacz to, czego nie chcesz." },
];
const WORKING: Record<DraftStage, { title: string; text: string }> = {
  directions: { title: "Załoga szuka kierunku", text: "Strateg sprawdza rynek i trendy, a potem układa trzy kierunki." },
  names: { title: "Strateg szuka nazw", text: "Za chwilę pokażemy nowe propozycje." },
  crew: { title: "Producent ustawia Załogę", text: "Dobiera wskazówki, skille i odbiorców do Twojej marki." },
};

function choiceFrom(draft: BrandDraft, index: number, direction: Direction, name: string): BrandChoice {
  const { heading_font, body_font, graphic_layout, caption_style, motion_style, style_note, tagline } = direction;
  return {
    direction: index, step: 0, mark: "", logo_layout: "beside",
    heading_font, body_font, graphic_layout, caption_style, motion_style, style_note, tagline,
    brand: {
      name, niche: direction.niche, audience: direction.audience, market: draft.brief.market, language: draft.brief.language,
      tone: direction.tone, voice_do: direction.voice_do.join("\n"), voice_avoid: direction.voice_avoid.join("\n"),
      colors: { primary: direction.primary, secondary: direction.secondary, accent: direction.accent },
      formats: draft.proposals?.formats ?? [], platforms: draft.proposals?.platforms ?? [],
    },
  };
}

export function FirstWavePage() {
  const { draftId } = useParams();
  return draftId ? <Creator key={draftId} draftId={draftId} /> : <Start />;
}

function Start() {
  const navigate = useNavigate();
  return <BriefForm initial={EMPTY_BRIEF} submit={async (brief) => {
    const draft = await api.startBrandDraft(brief);
    navigate(`/nowa-marka/kreator/${draft.id}`, { replace: true });
  }} />;
}

function BriefForm({ initial, submit, onCancel }: { initial: Brief; submit: (brief: Brief) => Promise<void>; onCancel?: () => void }) {
  const { first_wave: wave, languages } = useCatalog();
  const { data: integrations } = useLoad(() => api.integrations(), []);
  const [brief, setBrief] = useState(initial);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (change: Partial<Brief>) => setBrief((current) => ({ ...current, ...change }));
  const offline = integrations !== null && !integrations.some((item) => item.provider === "anthropic" && item.status === "connected");
  const [low, high] = wave.cost_usd;

  function toggleFeeling(key: string) {
    const on = brief.feelings.includes(key);
    if (!on && brief.feelings.length >= wave.max_feelings) return;
    set({ feelings: on ? brief.feelings.filter((item) => item !== key) : [...brief.feelings, key] });
  }

  async function send(event: FormEvent) {
    event.preventDefault();
    if (brief.idea.trim().length < 15) return setError("Opisz pomysł w jednym, dwóch zdaniach. Na tym opieramy całą resztę.");
    setBusy(true);
    setError("");
    try {
      await submit(brief);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  return (
    <form className="wizard" onSubmit={send} noValidate>
      <p className="wizard-count">{wave.name}</p>
      <h1>{wave.motto}</h1>
      <p className="lead">Opowiedz o pomyśle własnymi słowami. Wystarczy pierwsze pole, resztę podpowiemy.</p>
      {offline && <p className="notice notice-warn">Kreator pracuje na Claude. <Link to="/ustawienia">Podłącz Claude w Integracjach</Link> i wróć tutaj.</p>}
      <section className="card">
        <Field label="Co chcesz robić?" multiline autoFocus value={brief.idea} onChange={(idea) => set({ idea })} maxLength={1200}
          placeholder="np. Chcę sprzedawać kawę z małych palarni i uczyć ludzi, jak zaparzyć ją dobrze w domu." />
        <Field label="Dla kogo? (opcjonalnie)" value={brief.audience} onChange={(audience) => set({ audience })} maxLength={300}
          placeholder="np. Osoby, które mają ekspres i pierwszy raz kupują dobre ziarna" />
        <Field label="Co robisz inaczej niż inni? (opcjonalnie)" value={brief.edge} onChange={(edge) => set({ edge })} maxLength={500}
          placeholder="np. Sam próbuję każdą kawę i mówię też, które mi nie smakowały" />
        <Field label="Masz już nazwę? (opcjonalnie)" value={brief.name} onChange={(name) => set({ name })} maxLength={60}
          placeholder="Zostaw puste, a zaproponujemy kilka" />
        <p className="field-label">Jaka ma być? Wybierz do {wave.max_feelings}</p>
        <div className="chips feelings">
          {wave.feelings.map(({ key, name }) => (
            <button key={key} type="button" className={`chip${brief.feelings.includes(key) ? " chip-on" : ""}`}
              aria-pressed={brief.feelings.includes(key)} onClick={() => toggleFeeling(key)}>{name}</button>
          ))}
        </div>
        <details className="expert">
          <summary>Rynek i język: {brief.market}, {languages.find(({ key }) => key === brief.language)?.name}</summary>
          <Field label="Rynek" value={brief.market} onChange={(market) => set({ market })} maxLength={80} />
          <ChoiceGrid options={languages} selected={[brief.language]} multiple={false} onToggle={(language) => set({ language })} />
        </details>
      </section>
      {error && <ErrorNotice message={error} />}
      <div className="wizard-actions">
        <span className="muted small wizard-cost">Cała marka: około {low.toLocaleString("pl-PL")}–{formatUsd(high)}. Każdy płatny etap uruchamiasz sam.</span>
        {onCancel && <Button type="button" variant="secondary" onClick={onCancel}>Anuluj</Button>}
        <Button type="submit" disabled={busy || offline}>{busy ? "Zlecam…" : "Zaproponuj kierunki"}</Button>
      </div>
    </form>
  );
}

function Creator({ draftId }: { draftId: string }) {
  const { data: draft, setData, error, reload } = useLoad(() => api.brandDraft(draftId), [draftId]);
  const working = draft?.status === "working";

  useEffect(() => {
    if (!working) return;
    const timer = setInterval(reload, POLL_MS);
    return () => clearInterval(timer);
  }, [working, reload]);

  if (error) return <><ErrorNotice message={error} /><Link to="/nowa-marka">Nowa marka</Link></>;
  if (!draft) return <Loading />;
  if (working && draft.stage !== "names") return <Working stage={draft.stage} />;
  if (!draft.proposals) {
    return (
      <>
        {draft.error && <ErrorNotice message={draft.error} />}
        <BriefForm initial={draft.brief} submit={async (brief) => setData(await api.proposeDirections(draft.id, brief))} />
      </>
    );
  }
  return <Steps draft={draft} onDraft={setData} />;
}

function Working({ stage }: { stage: DraftStage }) {
  return (
    <section className="card working" aria-live="polite">
      <span className="working-mark" aria-hidden />
      <h1>{WORKING[stage].title}</h1>
      <p>{WORKING[stage].text} To zwykle trwa od jednej do trzech minut.</p>
      <p className="muted">Możesz zamknąć tę kartę. Praca czeka w <Link to="/nowa-marka">Nowa marka</Link>.</p>
    </section>
  );
}

function Steps({ draft, onDraft }: { draft: BrandDraft; onDraft: (draft: BrandDraft) => void }) {
  const navigate = useNavigate();
  const { first_wave: wave } = useCatalog();
  const [choice, setChoice] = useState(draft.choice);
  const [editingBrief, setEditingBrief] = useState(false);
  const [skipped, setSkipped] = useState<ReadonlySet<string>>(new Set());
  const [error, setError] = useState(draft.error);
  const [busy, setBusy] = useState(false);
  const { crew } = draft;
  const step = choice?.step ?? 0;
  const last = step === STEPS.length - 1;
  const searching = draft.status === "working";
  useEffect(() => setError(draft.error), [draft.error]);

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

  function go(to: number) {
    if (!choice) return setError("Wybierz jeden z kierunków.");
    if (to > step) {
      const missing = step >= 1 && !choice.brand.name.trim() ? "Wybierz albo wpisz nazwę marki."
        : step >= 2 ? missingFor("basics", choice.brand) || missingFor("channels", choice.brand) : "";
      if (missing) return setError(missing);
    }
    const next = { ...choice, step: to };
    run(async () => {
      onDraft(await api.keepChoice(draft.id, next));
      setChoice(next);
      window.scrollTo({ top: 0 });
    });
  }

  function choose(index: number, direction: Direction) {
    if (index !== choice?.direction) setChoice(choiceFrom(draft, index, direction, choice?.brand.name || draft.brief.name));
    setError("");
  }

  const create = (accepted: Crew | null) => run(async () => {
    const { brand_id } = await api.createFromDraft(draft.id, choice!, accepted);
    navigate(`/marka/${brand_id}/marka?nowa=1`);
  });
  const refreshCost = useCallback(() => { api.brandDraft(draft.id).then(onDraft, () => undefined); }, [draft.id, onDraft]);
  const askCrew = () => run(async () => {
    setSkipped(new Set());
    onDraft(await api.proposeCrew(draft.id, choice!));
  });

  if (editingBrief) {
    return <BriefForm initial={draft.brief} onCancel={() => setEditingBrief(false)}
      submit={async (brief) => onDraft(await api.proposeDirections(draft.id, brief))} />;
  }

  const props = choice && { draft, choice, busy: busy || searching, set: (change: Partial<BrandChoice>) => setChoice({ ...choice, ...change }) };
  return (
    <div className="creator">
      <p className="wizard-count">{wave.name} · krok {step + 1} z {STEPS.length}</p>
      <div className="wizard-bar" aria-hidden><span style={{ width: `${((step + 1) / STEPS.length) * 100}%` }} /></div>
      <h1>{STEPS[step].title}</h1>
      <p className="lead">{STEPS[step].lead}</p>

      {step === 0 && <DirectionStep draft={draft} chosen={choice?.direction ?? null} onChoose={choose} />}
      {props && step === 1 && (
        <NameStep {...props} onMore={() => run(async () => {
          await api.keepChoice(draft.id, choice);
          onDraft(await api.proposeNames(draft.id));
        })} />
      )}
      {props && step === 2 && <WordsStep {...props} />}
      {props && step === 3 && <LookStep {...props} />}
      {props && step === 4 && (
        <LogoStudio owner={`/api/first-wave/${draft.id}`} nameByDefault
          choice={props.choice.mark ? { mark: props.choice.mark, layout: props.choice.logo_layout ?? "beside" } : null}
          onWorked={refreshCost} onChange={(logo) => props.set({ mark: logo?.mark ?? "", logo_layout: logo?.layout ?? "beside" })} />
      )}
      {last && (crew ? (
        <CrewStep crew={crew} skipped={skipped} onToggle={(id) => setSkipped((current) => {
          const next = new Set(current);
          if (!next.delete(id)) next.add(id);
          return next;
        })} />
      ) : (
        <section className="card">
          <h2>Załoga zna już Twoją markę. Teraz dostanie zadania.</h2>
          <p>Producent przygotuje wskazówki dla agentów, własne skille, zasady i segmenty odbiorców. Kosztuje to zwykle kilka centów.</p>
          <div className="row">
            <Button type="button" disabled={busy} onClick={askCrew}>{busy ? "Zlecam…" : "Ustaw Załogę"}</Button>
            <Button type="button" variant="secondary" disabled={busy} onClick={() => create(null)}>Pomiń i utwórz markę</Button>
          </div>
        </section>
      ))}

      {error && <ErrorNotice message={error} />}
      <div className="sticky-actions">
        <span className="muted small wizard-cost">Dotychczasowy koszt: {formatUsd(draft.cost_usd)}</span>
        {step === 0 && <Button type="button" variant="quiet" onClick={() => setEditingBrief(true)}>Zmień odpowiedzi albo kierunki</Button>}
        {step > 0 && <Button type="button" variant="secondary" disabled={busy} onClick={() => go(step - 1)}>Wstecz</Button>}
        {last && crew && <Button type="button" variant="quiet" disabled={busy} onClick={askCrew}>Przygotuj Załogę ponownie</Button>}
        {!last && <Button type="button" disabled={busy || searching} onClick={() => go(step + 1)}>Dalej</Button>}
        {last && crew && (
          <Button type="button" disabled={busy} onClick={() => create(keptCrew(crew, skipped))}>
            {busy ? "Tworzę markę…" : `Utwórz markę ${choice?.brand.name}`}
          </Button>
        )}
      </div>
    </div>
  );
}

import { useRef, useState } from "react";
import { useOutletContext, useSearchParams } from "react-router-dom";
import { api } from "../api";
import { nameOf, useCatalog } from "../catalog";
import type { BrandContext } from "../components/Layout";
import { PlatformMark } from "../components/PlatformMark";
import { PartnersPanel } from "../components/PartnersPanel";
import { Badge, Button, ConfirmButton, Drawer, ErrorNotice, Field, Hint, Loading, PageHeader, Tabs } from "../components/ui";
import { useLoad } from "../useLoad";
import type { AdTargeting, Segment, SegmentInput } from "../types";

const TABS = [["segmenty", "Segmenty i persony"], ["partnerzy", "Partnerzy i twórcy"]] as const;

export function AudiencePage() {
  const { brand } = useOutletContext<BrandContext>();
  const [params, setParams] = useSearchParams();
  const view = params.get("widok") === "partnerzy" ? "partnerzy" : "segmenty";
  return (
    <>
      <PageHeader kicker="Port · Odbiorcy i partnerzy" title="Harbor" lead="Dla kogo tworzysz i z kim współpracujesz." />
      <Tabs label="Odbiorcy" tabs={TABS} value={view} onChange={(key) => setParams({ widok: key })} />
      {view === "partnerzy" ? <PartnersPanel brand={brand} /> : <Segments brandId={brand.id} />}
    </>
  );
}

const EMPTY: SegmentInput = {
  name: "", persona: "", age_min: null, age_max: null, genders: [], locations: [], interests: [], pains: [],
  motivations: [], platforms: [], angles: [], exclusions: [], priority: 2,
};
const PRIORITY: Record<number, string> = { 1: "Najważniejszy", 2: "Ważny", 3: "Dodatkowy" };

function Segments({ brandId }: { brandId: string }) {
  const { data, setData, error } = useLoad(() => api.segments(brandId), [brandId]);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState("");
  const [notes, setNotes] = useState<string[]>([]);
  const [adding, setAdding] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  if (error) return <ErrorNotice message={error} />;
  if (!data) return <Loading />;

  async function run(action: () => Promise<Segment[]>) {
    setBusy(true);
    setActionError("");
    try {
      setData(await action());
    } catch (e) {
      setActionError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const proposed = data.filter((segment) => segment.status === "proposed");
  const active = data.filter((segment) => segment.status === "active");

  return (
    <>
      <div className="toolbar">
        <Button disabled={busy} onClick={() => run(() => api.proposeSegments(brandId))}>
          {busy ? "Strateg pracuje…" : "Zaproponuj segmenty"}
        </Button>
        <Button variant="secondary" onClick={() => setAdding(true)}>Dodaj segment</Button>
        <Button variant="quiet" onClick={() => input.current?.click()}>Import CSV</Button>
        <a className="button button-quiet" href={api.segmentsCsvUrl(brandId)}>Eksport CSV</a>
        <Hint>
          <p>Segmenty prowadzą agentów przy pisaniu i dają gotowe targetowanie reklam. Strateg korzysta z Brand DNA,
            danych Twoich kont i konkurencji oraz wyników publikacji (kilka centów).</p>
          <p>CSV: kolumny jak w eksporcie, listy rozdzielone przecinkiem.</p>
        </Hint>
        <input ref={input} type="file" accept=".csv,text/csv" hidden onChange={(e) => {
          const file = e.target.files?.[0];
          if (!file) return;
          run(async () => {
            const result = await api.importSegments(brandId, file);
            setNotes([`Dodano segmentów: ${result.added}.`, ...result.notes]);
            return result.segments;
          });
          e.target.value = "";
        }} />
      </div>
      {actionError && <ErrorNotice message={actionError} />}
      {notes.length > 0 && <div className="notice notice-info">{notes.map((note) => <p key={note}>{note}</p>)}</div>}
      {adding && (
        <Drawer wide label="Nowy segment" title="Nowy segment" onClose={() => setAdding(false)}>
          <SegmentForm initial={EMPTY} onCancel={() => setAdding(false)}
            onSave={(value) => run(async () => { const list = await api.createSegment(brandId, value); setAdding(false); return list; })} />
        </Drawer>
      )}

      {proposed.length > 0 && (
        <section>
          <h2 className="section-title">Propozycje Stratega</h2>
          <div className="segment-grid">
            {proposed.map((segment) => (
              <SegmentCard key={segment.id} segment={segment} brandId={brandId} run={run} proposal />
            ))}
          </div>
        </section>
      )}
      <section>
        <h2 className="section-title">Segmenty marki</h2>
        {active.length === 0 ? <p className="empty">Nie ma jeszcze segmentów. Poproś Stratega o propozycje albo dodaj własny.</p> : (
          <div className="segment-grid">
            {active.map((segment) => <SegmentCard key={segment.id} segment={segment} brandId={brandId} run={run} />)}
          </div>
        )}
      </section>
    </>
  );
}

function Chips({ values }: { values: string[] }) {
  return <span className="chips">{values.map((value) => <span key={value} className="chip-static">{value}</span>)}</span>;
}

function SegmentCard({ segment, brandId, run, proposal }: {
  segment: Segment; brandId: string; run: (action: () => Promise<Segment[]>) => Promise<void>; proposal?: boolean;
}) {
  const catalog = useCatalog();
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState(false);
  const age = segment.age_min || segment.age_max ? `${segment.age_min ?? "?"}–${segment.age_max ?? "?"} lat` : "";
  const facts = [age, segment.genders.join(", "), segment.locations.slice(0, 3).join(", ")].filter(Boolean).join(" · ");
  const { id: _id, source: _source, status: _status, targeting: _targeting, ...initial } = segment;
  const close = () => { setOpen(false); setEditing(false); };
  const lists: [string, string[]][] = [
    ["Zainteresowania", segment.interests], ["Problemy", segment.pains], ["Motywacje", segment.motivations],
    ["Jak do nich mówić", segment.angles], ["Wykluczenia w reklamach", segment.exclusions],
  ];

  return (
    <article className={`tile segment-card${proposal ? " tile-empty" : ""}`}>
      <button type="button" className="segment-open" onClick={() => setOpen(true)} aria-label={`${segment.name}: szczegóły segmentu`}>
        <span className="segment-avatar" aria-hidden>{segment.name.slice(0, 1).toUpperCase()}</span>
        <span className="row-main"><strong className="clamp-2" title={segment.name}>{segment.name}</strong></span>
        {proposal ? <Badge tone="warn">Propozycja</Badge> : <Badge>{PRIORITY[segment.priority]}</Badge>}
        <span className="segment-facts muted small">{facts}</span>
        <span className="segment-persona clamp-2">{segment.persona}</span>
        <Chips values={segment.interests.slice(0, 3)} />
      </button>
      {proposal && (
        <div className="row">
          <Button onClick={() => run(() => api.acceptSegment(brandId, segment.id))}>Akceptuj</Button>
          <Button variant="quiet" onClick={() => run(() => api.deleteSegment(brandId, segment.id))}>Odrzuć</Button>
        </div>
      )}
      {open && (
        <Drawer wide label={segment.name} title={segment.name} kicker={facts} onClose={close}
          footer={!editing && (
            <>
              <Button variant="secondary" onClick={() => setEditing(true)}>Edytuj</Button>
              <ConfirmButton label="Usuń" question="Usunąć segment?" onConfirm={() => run(() => api.deleteSegment(brandId, segment.id))} />
            </>
          )}>
          {editing ? (
            <SegmentForm initial={initial} onCancel={() => setEditing(false)} onSave={(value) => run(async () => {
              const list = await api.updateSegment(brandId, segment.id, value);
              setEditing(false);
              return list;
            })} />
          ) : (
            <>
              <p>{segment.persona}</p>
              {lists.filter(([, values]) => values.length > 0).map(([label, values]) => (
                <div key={label}><h3>{label}</h3><Chips values={values} /></div>
              ))}
              {segment.platforms.length > 0 && (
                <div><h3>Serwisy</h3><span className="chips">{segment.platforms.map((p) => (
                  <span key={p} className="platform-name"><PlatformMark platform={p} />{nameOf(catalog.platforms, p)}</span>
                ))}</span></div>
              )}
              <h3>Targetowanie reklam</h3>
              <Targeting segment={segment} />
            </>
          )}
        </Drawer>
      )}
    </article>
  );
}

function targetingText(title: string, values: AdTargeting): string {
  return [title, ...Object.entries(values).map(([key, value]) =>
    `${key}: ${Array.isArray(value) ? value.join(", ") || "—" : value}`)].join("\n");
}

function Targeting({ segment }: { segment: Segment }) {
  const [copied, setCopied] = useState("");
  return (
    <div className="targeting">
      {([["meta", "Meta Ads (Facebook, Instagram)"], ["tiktok", "TikTok Ads"]] as const).map(([key, title]) => (
        <div key={key}>
          <div className="row">
            <strong>{title}</strong>
            <Button variant="quiet" onClick={async () => {
              try { await navigator.clipboard.writeText(targetingText(title, segment.targeting[key])); setCopied(key); } catch { setCopied(""); }
            }}>{copied === key ? "Skopiowano ✓" : "Kopiuj"}</Button>
          </div>
          <dl>
            {Object.entries(segment.targeting[key]).map(([label, value]) => (
              <div key={label}><dt>{label}</dt><dd>{Array.isArray(value) ? value.join(", ") || "—" : value}</dd></div>
            ))}
          </dl>
        </div>
      ))}
      <p className="field-hint">{segment.targeting.hint}</p>
    </div>
  );
}

const LIST_FIELDS: [keyof SegmentInput, string, string][] = [
  ["genders", "Płeć", "np. kobiety"], ["locations", "Lokalizacje", "np. Polska, Warszawa"],
  ["interests", "Zainteresowania", "np. kawa, rodzicielstwo"], ["pains", "Problemy i obawy", "np. brak czasu"],
  ["motivations", "Motywacje", "np. chcę robić lepszą kawę"], ["platforms", "Serwisy", "instagram, tiktok, youtube"],
  ["angles", "Jak do nich mówić", "np. szybkie triki"], ["exclusions", "Wykluczenia w reklamach", "np. poniżej 18 lat"],
];

function SegmentForm({ initial, onSave, onCancel }: {
  initial: SegmentInput; onSave: (value: SegmentInput) => void; onCancel: () => void;
}) {
  const [value, setValue] = useState(initial);
  const [lists, setLists] = useState<Record<string, string>>(
    Object.fromEntries(LIST_FIELDS.map(([key]) => [key, (initial[key] as string[]).join(", ")])));
  const age = (text: string) => (text.trim() ? Number(text) : null);

  return (
    <form onSubmit={(e) => {
      e.preventDefault();
      onSave({ ...value, ...Object.fromEntries(LIST_FIELDS.map(([key]) =>
        [key, lists[key].split(",").map((item) => item.trim()).filter(Boolean)])) });
    }}>
      <Field label="Nazwa segmentu" value={value.name} onChange={(name) => setValue({ ...value, name })} maxLength={80} />
      <Field label="Persona" multiline value={value.persona} onChange={(persona) => setValue({ ...value, persona })}
        maxLength={600} placeholder="Kim jest, w jakiej sytuacji, czego szuka." />
      <div className="row">
        <label className="field"><span className="field-label">Wiek od</span>
          <input type="number" min={13} max={99} value={value.age_min ?? ""} onChange={(e) => setValue({ ...value, age_min: age(e.target.value) })} /></label>
        <label className="field"><span className="field-label">Wiek do</span>
          <input type="number" min={13} max={99} value={value.age_max ?? ""} onChange={(e) => setValue({ ...value, age_max: age(e.target.value) })} /></label>
        <label className="field"><span className="field-label">Priorytet</span>
          <select value={value.priority} onChange={(e) => setValue({ ...value, priority: Number(e.target.value) })}>
            {Object.entries(PRIORITY).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select></label>
      </div>
      <div className="segment-form-grid">
        {LIST_FIELDS.map(([key, label, placeholder]) => (
          <Field key={key} label={label} value={lists[key]} placeholder={placeholder}
            onChange={(text) => setLists({ ...lists, [key]: text })} maxLength={600} hint="Rozdziel przecinkami." />
        ))}
      </div>
      <div className="row">
        <Button type="submit" disabled={value.name.trim().length < 2}>Zapisz segment</Button>
        <Button variant="quiet" onClick={onCancel}>Anuluj</Button>
      </div>
    </form>
  );
}

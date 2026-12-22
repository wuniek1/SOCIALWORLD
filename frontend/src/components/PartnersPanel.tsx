import { useRef, useState } from "react";
import { api } from "../api";
import { nameOf, useCatalog } from "../catalog";
import { formatCompact } from "../format";
import { useLoad } from "../useLoad";
import type { Brand, Partner, PartnerInput, PartnersOverview } from "../types";
import { AccountAvatar } from "./AccountAvatar";
import { Badge, Button, ConfirmButton, Drawer, ErrorNotice, Field, Hint, Loading } from "./ui";

const BOARD = ["idea", "contacted", "talks", "active", "done"];
const EMPTY: PartnerInput = {
  name: "", kind: "creator", platform: "", url: "", followers: null, niche: "", email: "", stage: "idea",
  segment_ids: [], notes: "", last_contact: null,
};

const toInput = ({ id: _id, thumbnail_url: _picture, fit_score: _score, fit_reason: _reason, ideas: _ideas, ...rest }: Partner): PartnerInput => rest;

export function PartnersPanel({ brand }: { brand: Brand }) {
  const { data, setData, error } = useLoad(() => api.partners(brand.id), [brand.id]);
  const { data: segments } = useLoad(() => api.segments(brand.id), [brand.id]);
  const [actionError, setActionError] = useState("");
  const [notes, setNotes] = useState<string[]>([]);
  const [adding, setAdding] = useState(false);
  const [picking, setPicking] = useState(false);
  const [busy, setBusy] = useState<number | null>(null);
  const input = useRef<HTMLInputElement>(null);
  if (error) return <ErrorNotice message={error} />;
  if (!data) return <Loading />;

  async function run(action: () => Promise<PartnersOverview>, partnerId: number | null = null) {
    setBusy(partnerId);
    setActionError("");
    try {
      setData(await action());
    } catch (e) {
      setActionError((e as Error).message);
    } finally {
      setBusy(null);
    }
  }

  const segmentName = (id: number) => segments?.find((segment) => segment.id === id)?.name;
  const rejected = data.partners.filter((partner) => partner.stage === "rejected");

  return (
    <>
      <div className="toolbar">
        <Button onClick={() => setAdding(true)}>Dodaj partnera</Button>
        {data.candidates.length > 0 && (
          <Button variant="secondary" onClick={() => setPicking(!picking)}>Z wyszukiwania konkurencji ({data.candidates.length})</Button>
        )}
        <Button variant="quiet" onClick={() => input.current?.click()}>Import CSV</Button>
        <a className="button button-quiet" href={api.partnersCsvUrl(brand.id)}>Eksport CSV</a>
        <Hint>
          <p>„Oceń dopasowanie”: Strateg porównuje partnera z Brand DNA i segmentami odbiorców, wskazuje pasujące
            segmenty i proponuje formy współpracy (kilka centów).</p>
          <p>CSV: kolumny nazwa, rodzaj, serwis, profil, obserwujacy, nisza, email, etap, notatki.</p>
        </Hint>
        <input ref={input} type="file" accept=".csv,text/csv" hidden onChange={(e) => {
          const file = e.target.files?.[0];
          if (!file) return;
          run(async () => {
            const result = await api.importPartners(brand.id, file);
            setNotes([`Dodano partnerów: ${result.added}.`, ...result.notes]);
            return result;
          });
          e.target.value = "";
        }} />
      </div>
      {actionError && <ErrorNotice message={actionError} />}
      {notes.length > 0 && <div className="notice notice-info">{notes.map((note) => <p key={note}>{note}</p>)}</div>}
      {picking && <Candidates brandId={brand.id} data={data} onAdd={(ids) => run(async () => { const next = await api.partnersFromCandidates(brand.id, ids); setPicking(false); return next; })} />}
      {adding && (
        <Drawer wide label="Nowy partner" title="Nowy partner" onClose={() => setAdding(false)}>
          <PartnerForm initial={EMPTY} data={data} segments={segments ?? []} onCancel={() => setAdding(false)}
            onSave={(value) => run(async () => { const next = await api.savePartner(brand.id, value); setAdding(false); return next; })} />
        </Drawer>
      )}

      <div className="board">
        {BOARD.map((stage) => {
          const column = data.partners.filter((partner) => partner.stage === stage);
          return (
            <section key={stage} className="board-column">
              <h3>{data.stages[stage]} <span className="muted">{column.length}</span></h3>
              {column.map((partner) => (
                <PartnerCard key={partner.id} brandId={brand.id} partner={partner} data={data} segments={segments ?? []} busy={busy === partner.id}
                  segmentName={segmentName}
                  onSave={(value) => run(() => api.savePartner(brand.id, value, partner.id), partner.id)}
                  onAssess={() => run(() => api.assessPartner(brand.id, partner.id), partner.id)}
                  onDelete={() => run(() => api.deletePartner(brand.id, partner.id), partner.id)} />
              ))}
            </section>
          );
        })}
      </div>
      {rejected.length > 0 && (
        <details className="card">
          <summary>Odrzuceni ({rejected.length})</summary>
          <ul>{rejected.map((partner) => <li key={partner.id}>{partner.name}</li>)}</ul>
        </details>
      )}
    </>
  );
}

function Candidates({ brandId, data, onAdd }: { brandId: string; data: PartnersOverview; onAdd: (ids: number[]) => void }) {
  const [chosen, setChosen] = useState<number[]>([]);
  return (
    <section className="card">
      <h3>Konta z wyszukiwania konkurencji</h3>
      <ul className="candidate-pick">
        {data.candidates.map((candidate) => (
          <li key={candidate.id}>
            <label className="checkbox">
              <input type="checkbox" checked={chosen.includes(candidate.id)} onChange={(e) =>
                setChosen(e.target.checked ? [...chosen, candidate.id] : chosen.filter((id) => id !== candidate.id))} />
              <AccountAvatar brandId={brandId} kind="candidate" account={candidate} name={candidate.title} />
              <span className="row-main">
                <span><strong>{candidate.title}</strong>
                  {candidate.followers !== null && <span className="muted small"> {formatCompact(candidate.followers)} obserwujących</span>}</span>
                {candidate.reason && <span className="muted small">{candidate.reason}</span>}
              </span>
            </label>
          </li>
        ))}
      </ul>
      <Button disabled={chosen.length === 0} onClick={() => onAdd(chosen)}>Dodaj wybrane ({chosen.length})</Button>
    </section>
  );
}

function PartnerCard({ brandId, partner, data, segments, busy, segmentName, onSave, onAssess, onDelete }: {
  brandId: string; partner: Partner; data: PartnersOverview; segments: { id: number; name: string }[]; busy: boolean;
  segmentName: (id: number) => string | undefined;
  onSave: (value: PartnerInput) => void; onAssess: () => void; onDelete: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const [open, setOpen] = useState(false);
  const avatar = <AccountAvatar brandId={brandId} kind="partner" account={partner} name={partner.name} />;
  const tone = partner.fit_score === null ? "neutral" : partner.fit_score >= 75 ? "ok" : partner.fit_score >= 50 ? "warn" : "error";
  return (
    <article className="tile partner-card">
      <button type="button" className="partner-open" onClick={() => setOpen(true)} aria-label={`${partner.name}: szczegóły partnera`}>
        {avatar}
        <span className="row-main">
          <strong className="clamp-2">{partner.name}</strong>
          <span className="muted small">{data.kinds[partner.kind]}{partner.followers !== null && ` · ${formatCompact(partner.followers)}`}</span>
        </span>
        {partner.fit_score !== null && <Badge tone={tone}>{partner.fit_score}</Badge>}
      </button>
      <select className="select-small" aria-label={`Etap współpracy: ${partner.name}`} value={partner.stage}
        onChange={(e) => onSave({ ...toInput(partner), stage: e.target.value })}>
        {Object.entries(data.stages).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
      </select>
      {open && (
        <Drawer wide label={partner.name} title={partner.name} onClose={() => { setOpen(false); setEditing(false); }}
          avatar={avatar}
          kicker={<>{partner.niche || data.kinds[partner.kind]}
            {partner.url && <> · <a href={partner.url} target="_blank" rel="noreferrer">Otwórz profil</a></>}</>}
          footer={!editing && (
            <>
              <Button variant="secondary" onClick={() => setEditing(true)}>Edytuj</Button>
              <Button variant="quiet" disabled={busy} onClick={onAssess}>{busy ? "Oceniam…" : "Oceń dopasowanie"}</Button>
              <ConfirmButton label="Usuń" question="Usunąć partnera?" onConfirm={onDelete} />
            </>
          )}>
          {editing ? (
            <PartnerForm initial={toInput(partner)} data={data} segments={segments} onCancel={() => setEditing(false)}
              onSave={(value) => { onSave(value); setEditing(false); }} />
          ) : (
            <>
              <dl className="stats">
                <div><dt>Dopasowanie</dt><dd>{partner.fit_score ?? "—"}</dd></div>
                <div><dt>Obserwujący</dt><dd>{partner.followers === null ? "—" : formatCompact(partner.followers)}</dd></div>
                <div><dt>Etap</dt><dd>{data.stages[partner.stage]}</dd></div>
              </dl>
              {partner.fit_reason && <p>{partner.fit_reason}</p>}
              {partner.segment_ids.length > 0 && (
                <span className="chips">{partner.segment_ids.map((id) => segmentName(id) && <span key={id} className="chip-static">{segmentName(id)}</span>)}</span>
              )}
              {partner.ideas.length > 0 && <><h3>Pomysły na współpracę</h3><ul>{partner.ideas.map((idea) => <li key={idea}>{idea}</li>)}</ul></>}
              {partner.notes && <><h3>Notatki</h3><p className="pre">{partner.notes}</p></>}
              {partner.email && <p><a href={`mailto:${partner.email}`}>{partner.email}</a></p>}
            </>
          )}
        </Drawer>
      )}
    </article>
  );
}

function PartnerForm({ initial, data, segments, onSave, onCancel }: {
  initial: PartnerInput; data: PartnersOverview; segments: { id: number; name: string }[];
  onSave: (value: PartnerInput) => void; onCancel: () => void;
}) {
  const catalog = useCatalog();
  const [value, setValue] = useState(initial);
  const set = (change: Partial<PartnerInput>) => setValue({ ...value, ...change });
  return (
    <form onSubmit={(e) => { e.preventDefault(); onSave(value); }}>
      <div className="segment-form-grid">
        <Field label="Nazwa" value={value.name} onChange={(name) => set({ name })} maxLength={120} />
        <label className="field"><span className="field-label">Rodzaj</span>
          <select value={value.kind} onChange={(e) => set({ kind: e.target.value })}>
            {Object.entries(data.kinds).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select></label>
        <label className="field"><span className="field-label">Serwis</span>
          <select value={value.platform} onChange={(e) => set({ platform: e.target.value })}>
            <option value="">—</option>
            {catalog.platforms.map((p) => <option key={p.key} value={p.key}>{nameOf(catalog.platforms, p.key)}</option>)}
          </select></label>
        <Field label="Adres profilu" value={value.url} onChange={(url) => set({ url })} maxLength={300} />
        <label className="field"><span className="field-label">Obserwujący</span>
          <input type="number" min={0} value={value.followers ?? ""}
            onChange={(e) => set({ followers: e.target.value === "" ? null : Number(e.target.value) })} /></label>
        <Field label="Nisza" value={value.niche} onChange={(niche) => set({ niche })} maxLength={200} />
        <Field label="E-mail" value={value.email} onChange={(email) => set({ email })} maxLength={200} />
        <label className="field"><span className="field-label">Ostatni kontakt</span>
          <input type="date" value={value.last_contact ?? ""} onChange={(e) => set({ last_contact: e.target.value || null })} /></label>
      </div>
      {segments.length > 0 && (
        <div className="field">
          <span className="field-label">Segmenty odbiorców</span>
          <div className="chips">
            {segments.map((segment) => {
              const on = value.segment_ids.includes(segment.id);
              return (
                <button key={segment.id} type="button" className={`chip${on ? " chip-on" : ""}`} aria-pressed={on}
                  onClick={() => set({ segment_ids: on ? value.segment_ids.filter((id) => id !== segment.id) : [...value.segment_ids, segment.id] })}>
                  {segment.name}
                </button>
              );
            })}
          </div>
        </div>
      )}
      <Field label="Notatki" multiline value={value.notes} onChange={(notes) => set({ notes })} maxLength={2000} />
      <div className="row">
        <Button type="submit" disabled={value.name.trim().length < 2}>Zapisz</Button>
        <Button variant="quiet" onClick={onCancel}>Anuluj</Button>
      </div>
    </form>
  );
}

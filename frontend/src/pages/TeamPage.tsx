import { useState } from "react";
import { useOutletContext, useSearchParams } from "react-router-dom";
import { api } from "../api";
import { useCatalog } from "../catalog";
import type { BrandContext } from "../components/Layout";
import { Badge, Button, ErrorNotice, Loading, PageHeader, Toggle } from "../components/ui";
import { useLoad } from "../useLoad";
import { SkillsPanel } from "../components/SkillsPanel";
import type { Agent, BrandSkill, TeamMember } from "../types";

export function TeamPage() {
  const { brand } = useOutletContext<BrandContext>();
  const { agents, groups } = useCatalog();
  const { data: team, setData: setTeam, error, reload: reloadTeam } = useLoad(() => api.team(brand.id), [brand.id]);
  const { data: skills, setData: setSkills, error: skillsError } = useLoad(() => api.skills(brand.id), [brand.id]);
  const [actionError, setActionError] = useState("");
  const [params, setParams] = useSearchParams();
  const view = params.get("widok") === "skille" ? "skille" : "zespol";

  if (error || skillsError) return <ErrorNotice message={error || skillsError} />;
  if (!team || !skills) return <Loading />;

  const replace = (member: TeamMember) =>
    setTeam(team.map((item) => (item.agent_key === member.agent_key ? member : item)));

  async function run(action: () => Promise<TeamMember>, onDone: (member: TeamMember) => void) {
    setActionError("");
    try {
      onDone(await action());
    } catch (e) {
      setActionError((e as Error).message);
    }
  }

  const memberOf = (key: string) => team.find((member) => member.agent_key === key);
  const active = team.filter((member) => member.enabled).length;

  return (
    <>
      <PageHeader title="Zespół"
        lead={`${active} z ${team.length} agentów pracuje dla marki ${brand.name}. Rdzeń zespołu działa zawsze. Brakujące role dodasz w każdej grupie.`} />
      <div className="tabs" role="tablist" aria-label="Zespół">
        {([["zespol", "Zespół"], ["skille", "Skille"]] as const).map(([key, label]) => (
          <button key={key} role="tab" aria-selected={view === key} className={`tab ${view === key ? "tab-active" : ""}`}
            onClick={() => setParams({ widok: key })}>
            {label}
          </button>
        ))}
      </div>
      {actionError && <ErrorNotice message={actionError} />}

      {view === "skille" && (
        <SkillsPanel brandId={brand.id} team={team} skills={skills}
          onChange={async (next) => { setSkills(next); await reloadTeam(); }} />
      )}
      {view === "zespol" && groups.map((group) => (
        <section key={group.key} className="card">
          <h2>{group.name}</h2>
          <ul className="agent-list">
            {agents.filter((agent) => agent.group === group.key).map((agent) => {
              const member = memberOf(agent.key);
              return member ? (
                <AgentRow key={agent.key} member={member} agent={agent} skills={skills}
                  onChange={(change) => run(() => api.updateAgent(brand.id, agent.key, change), replace)}
                  onReset={() => run(() => api.resetAgent(brand.id, agent.key), replace)} />
              ) : (
                <AvailableRow key={agent.key} agent={agent}
                  onAdd={() => run(() => api.addAgent(brand.id, agent.key), (added) => setTeam([...team, added]))} />
              );
            })}
          </ul>
        </section>
      ))}
    </>
  );
}

function AvailableRow({ agent, onAdd }: { agent: Agent; onAdd: () => void }) {
  const { formats } = useCatalog();
  const neededFor = formats.filter((format) => agent.formats.includes(format.key)).map((format) => format.name);
  const reason = agent.when_needed || `Przydaje się przy: ${neededFor.join(", ")}.`;

  return (
    <li className="agent-row agent-available">
      <div className="agent-main">
        <strong>{agent.name} <Badge>Poza zespołem</Badge></strong>
        <span>{agent.duty}</span>
        <span className="agent-reason">{reason}</span>
      </div>
      <Button variant="secondary" onClick={onAdd}>Dodaj do zespołu</Button>
    </li>
  );
}

type RowProps = {
  agent: Agent;
  member: TeamMember;
  skills: BrandSkill[];
  onChange: (change: Partial<TeamMember>) => void;
  onReset: () => void;
};

const COLLABORATION_HINTS: Record<string, string> = {
  single: "Agent pisze jeden szkic, a oceniają go Strażnik marki i Kontrola jakości.",
  author_reviewer: "Redaktor (GPT, gdy jest podłączony, inaczej ten sam model) wypisuje poprawki, a agent pisze szkic od nowa według nich. Lepszy hak i rytm, ok. 2× koszt szkicu.",
  two_proposals: "Agent pisze dwie propozycje z innym hakiem i budową; obie przechodzą kontrolę, a w projekcie wybierasz lepszą.",
};

function AgentRow({ agent, member, skills, onChange, onReset }: RowProps) {
  const { models, collaboration, collaborative } = useCatalog();
  const canCollaborate = collaborative.includes(agent.key);
  const [open, setOpen] = useState(false);
  const assigned = member.skills.map((key) => skills.find((skill) => skill.key === key)).filter((s) => s !== undefined);

  return (
    <li className={`agent-row ${member.enabled ? "" : "agent-off"}`}>
      <div className="agent-main">
        <strong>
          {agent.name} {agent.core && <Badge>Rdzeń</Badge>} {member.instructions && <Badge tone="warn">Własna instrukcja</Badge>}
        </strong>
        <span>{agent.duty}</span>
        <span className="agent-skills">
          Skille: {assigned.length ? assigned.map((skill) => skill.name).join(", ") : "brak"}
        </span>
      </div>
      <Button variant="quiet" aria-expanded={open} onClick={() => setOpen(!open)}>
        {open ? "Zwiń" : "Ustawienia"}
      </Button>
      <Toggle label={`${agent.name} – włączony`} checked={member.enabled} disabled={agent.core}
        onChange={(enabled) => onChange({ enabled })} />

      {open && (
        <div className="agent-settings">
          <p className="example"><span>Przykład pracy:</span> {agent.example}</p>
          <div className="settings-grid">
            <label className="field">
              <span className="field-label">Model</span>
              <select value={member.model} onChange={(e) => onChange({ model: e.target.value })}>
                {Object.entries(models).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
              </select>
              <span className="field-hint">
                {agent.key === "quality_control"
                  ? "Automatycznie: GPT z wyszukiwaniem w sieci, gdy OpenAI jest podłączony (niezależna kontrola faktów), inaczej Claude."
                  : "Automatycznie: Claude. GPT wymaga podłączonego OpenAI i kosztuje ok. 4 razy więcej za token."}
              </span>
            </label>
            {canCollaborate && (
              <label className="field">
                <span className="field-label">Sposób pracy</span>
                <select value={member.collaboration} onChange={(e) => onChange({ collaboration: e.target.value })}>
                  {Object.entries(collaboration).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
                </select>
                <span className="field-hint">
                  {COLLABORATION_HINTS[member.collaboration] ?? COLLABORATION_HINTS.single}
                </span>
              </label>
            )}
          </div>
          <AgentSkills agent={agent} assigned={assigned} skills={skills}
            onChange={(keys) => onChange({ skills: keys })} />
          <InstructionsEditor key={member.instructions ?? "studio"} agent={agent} member={member} onSave={(instructions) => onChange({ instructions })} />
          <Button variant="quiet" onClick={onReset}>Przywróć wszystkie ustawienia domyślne</Button>
        </div>
      )}
    </li>
  );
}

type EditorProps = { agent: Agent; member: TeamMember; onSave: (instructions: string) => void };

function InstructionsEditor({ agent, member, onSave }: EditorProps) {
  const current = member.instructions ?? agent.instructions;
  const [text, setText] = useState(current);
  return (
    <details className="expert" open={Boolean(member.instructions)}>
      <summary>Instrukcja roli (dla zaawansowanych)</summary>
      <p className="muted">
        Tak agent rozumie swoją pracę. Brand DNA, pamięć marki i skille dopisujemy do niej same. Zmiana dotyczy tylko tej marki.
      </p>
      <textarea className="instructions" value={text} maxLength={4000} rows={8}
        aria-label={`Instrukcja: ${agent.name}`} onChange={(e) => setText(e.target.value)} />
      <div className="row">
        <Button variant="secondary" disabled={text.trim() === current.trim()} onClick={() => onSave(text)}>Zapisz instrukcję</Button>
        {member.instructions && (
          <Button variant="quiet" onClick={() => { setText(agent.instructions); onSave(""); }}>Przywróć instrukcję Studio</Button>
        )}
      </div>
    </details>
  );
}

type SkillsProps = { agent: Agent; assigned: BrandSkill[]; skills: BrandSkill[]; onChange: (keys: string[]) => void };

function AgentSkills({ agent, assigned, skills, onChange }: SkillsProps) {
  const [choice, setChoice] = useState("");
  const keys = assigned.map((skill) => skill.key);
  const isDefault = keys.length === agent.skills.length && agent.skills.every((key) => keys.includes(key));
  const available = skills.filter((skill) => !keys.includes(skill.key));
  const suggested = available.filter((skill) => skill.agents.includes(agent.key));
  const own = available.filter((skill) => skill.custom);
  const other = available.filter((skill) => !skill.custom && !skill.agents.includes(agent.key));
  const group = (label: string, list: BrandSkill[]) => list.length > 0 && (
    <optgroup label={label}>
      {list.map((skill) => <option key={skill.key} value={skill.key}>{skill.name}</option>)}
    </optgroup>
  );

  return (
    <section className="agent-skill-list" aria-label={`Skille: ${agent.name}`}>
      <p className="field-label">Skille</p>
      {assigned.length === 0 && <p className="muted">Ten agent nie ma jeszcze skilli.</p>}
      <ul>
        {assigned.map((skill) => (
          <li key={skill.key}>
            <span>
              <strong>{skill.name}</strong> {skill.custom && <Badge>Własny</Badge>}
              {skill.summary && <span className="muted"> – {skill.summary}</span>}
            </span>
            <Button variant="quiet" onClick={() => onChange(keys.filter((key) => key !== skill.key))}
              aria-label={`Odejmij skill ${skill.name}`}>Odejmij</Button>
          </li>
        ))}
      </ul>
      {available.length > 0 && (
        <div className="row add-skill">
          <label className="field">
            <span className="field-label">Dodaj skill</span>
            <select value={choice} onChange={(e) => setChoice(e.target.value)}>
              <option value="">Wybierz skill…</option>
              {group("Polecane dla tej roli", suggested)}
              {group("Własne skille marki", own)}
              {group("Pozostałe skille Studio", other)}
            </select>
          </label>
          <Button variant="secondary" disabled={!choice} onClick={() => { onChange([...keys, choice]); setChoice(""); }}>
            Dodaj
          </Button>
        </div>
      )}
      {!isDefault && (
        <Button variant="quiet" onClick={() => onChange([...agent.skills])}>Przywróć domyślne skille</Button>
      )}
      <p className="muted">Treść skilli zmienisz w zakładce Skille.</p>
    </section>
  );
}

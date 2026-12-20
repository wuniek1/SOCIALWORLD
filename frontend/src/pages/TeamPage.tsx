import { useState } from "react";
import { useOutletContext } from "react-router-dom";
import { api } from "../api";
import { useCatalog } from "../catalog";
import type { BrandContext } from "../components/Layout";
import { Badge, Button, ErrorNotice, Loading, PageHeader, Toggle } from "../components/ui";
import { useLoad } from "../useLoad";
import type { Agent, TeamMember } from "../types";

export function TeamPage() {
  const { brand } = useOutletContext<BrandContext>();
  const { agents, groups } = useCatalog();
  const { data: team, setData: setTeam, error } = useLoad(() => api.team(brand.id), [brand.id]);
  const [actionError, setActionError] = useState("");

  if (error) return <ErrorNotice message={error} />;
  if (!team) return <Loading />;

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
      {actionError && <ErrorNotice message={actionError} />}

      {groups.map((group) => (
        <section key={group.key} className="card">
          <h2>{group.name}</h2>
          <ul className="agent-list">
            {agents.filter((agent) => agent.group === group.key).map((agent) => {
              const member = memberOf(agent.key);
              return member ? (
                <AgentRow key={agent.key} member={member} agent={agent}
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
  onChange: (change: Partial<TeamMember>) => void;
  onReset: () => void;
};

function AgentRow({ agent, member, onChange, onReset }: RowProps) {
  const { skills, models, collaboration } = useCatalog();
  const [open, setOpen] = useState(false);
  const fitting = skills.filter((skill) => skill.agents.includes(agent.key) || member.skills.includes(skill.key));
  const toggleSkill = (key: string) =>
    onChange({ skills: member.skills.includes(key) ? member.skills.filter((s) => s !== key) : [...member.skills, key] });

  return (
    <li className={`agent-row ${member.enabled ? "" : "agent-off"}`}>
      <div className="agent-main">
        <strong>{agent.name} {agent.core && <Badge>Rdzeń</Badge>}</strong>
        <span>{agent.duty}</span>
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
            </label>
            <label className="field">
              <span className="field-label">Sposób pracy</span>
              <select value={member.collaboration} onChange={(e) => onChange({ collaboration: e.target.value })}>
                {Object.entries(collaboration).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
              </select>
            </label>
          </div>
          {fitting.length > 0 && (
            <fieldset className="skills">
              <legend className="field-label">Skille</legend>
              {fitting.map((skill) => (
                <label key={skill.key} className="check">
                  <input type="checkbox" checked={member.skills.includes(skill.key)} onChange={() => toggleSkill(skill.key)} />
                  <span><strong>{skill.name}</strong> – {skill.summary}</span>
                </label>
              ))}
            </fieldset>
          )}
          <Button variant="quiet" onClick={onReset}>Przywróć domyślne</Button>
        </div>
      )}
    </li>
  );
}

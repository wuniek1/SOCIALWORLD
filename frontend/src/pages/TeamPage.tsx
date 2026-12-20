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

  const inTeam = new Set(team.map((member) => member.agent_key));
  const available = agents.filter((agent) => !inTeam.has(agent.key));
  const active = team.filter((member) => member.enabled).length;

  return (
    <>
      <PageHeader title="Zespół"
        lead={`${active} z ${team.length} agentów pracuje dla marki ${brand.name}. Rdzeń zespołu działa zawsze.`} />
      {actionError && <ErrorNotice message={actionError} />}

      {groups.map((group) => {
        const members = team.filter((member) => agents.find((a) => a.key === member.agent_key)?.group === group.key);
        if (members.length === 0) return null;
        return (
          <section key={group.key} className="card">
            <h2>{group.name}</h2>
            <ul className="agent-list">
              {members.map((member) => (
                <AgentRow key={member.agent_key} member={member} agent={agents.find((a) => a.key === member.agent_key)!}
                  onChange={(change) => run(() => api.updateAgent(brand.id, member.agent_key, change), replace)}
                  onReset={() => run(() => api.resetAgent(brand.id, member.agent_key), replace)} />
              ))}
            </ul>
          </section>
        );
      })}

      {available.length > 0 && (
        <section className="card">
          <h2>Dodaj z katalogu</h2>
          <p className="field-hint">Role, których marka jeszcze nie używa.</p>
          <ul className="agent-list">
            {available.map((agent) => (
              <li key={agent.key} className="agent-row">
                <div className="agent-main">
                  <strong>{agent.name}</strong>
                  <span>{agent.duty}</span>
                </div>
                <Button variant="secondary"
                  onClick={() => run(() => api.addAgent(brand.id, agent.key), (member) => setTeam([...team, member]))}>
                  Dodaj
                </Button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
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

import { useState, type FormEvent } from "react";
import { api } from "../api";
import { useCatalog } from "../catalog";
import type { BrandSkill, CustomSkillInput, TeamMember } from "../types";
import { Badge, Button, ErrorNotice, Field } from "./ui";

type Props = {
  brandId: string;
  team: TeamMember[];
  skills: BrandSkill[];
  onChange: (skills: BrandSkill[]) => Promise<void>;
};

const EMPTY: CustomSkillInput = { name: "", summary: "", instructions: "", agents: [] };

export function SkillsPanel({ brandId, team, skills, onChange }: Props) {
  const { agents } = useCatalog();
  const [adding, setAdding] = useState(false);
  const nameOf = (key: string) => agents.find((agent) => agent.key === key)?.name ?? key;
  const usedBy = (key: string) => team.filter((m) => m.skills.includes(key)).map((m) => nameOf(m.agent_key));
  const own = skills.filter((skill) => skill.custom);
  const studio = skills.filter((skill) => !skill.custom);

  return (
    <>
      <p className="muted">
        Skill to stała procedura, którą agent stosuje przy pracy, np. „hak w 3 sekundy”. Zmiany dotyczą tylko tej marki.
      </p>
      <section className="card">
        <div className="section-head">
          <h2>Własne skille marki</h2>
          {!adding && <Button onClick={() => setAdding(true)}>Dodaj własny skill</Button>}
        </div>
        {adding && (
          <CustomSkillForm team={team} nameOf={nameOf} initial={EMPTY} submitLabel="Dodaj skill"
            onCancel={() => setAdding(false)}
            onSubmit={async (skill) => { await onChange(await api.addSkill(brandId, skill)); setAdding(false); }} />
        )}
        {own.length === 0 && !adding && (
          <p className="muted">Brak. Dodaj własną procedurę albo przenieś skille z innego AI w „Przenieś markę”.</p>
        )}
        {own.map((skill) => (
          <details key={skill.key} className="skill-card">
            <summary><strong>{skill.name}</strong> <span className="muted">{usedBy(skill.key).join(", ") || "nieprzypisany"}</span></summary>
            <CustomSkillForm team={team} nameOf={nameOf} submitLabel="Zapisz skill"
              initial={{ name: skill.name, summary: skill.summary, instructions: skill.instructions,
                agents: team.filter((m) => m.skills.includes(skill.key)).map((m) => m.agent_key) }}
              onSubmit={async (data) => onChange(await api.updateSkill(brandId, skill.key, data))}
              onDelete={async () => onChange(await api.deleteSkill(brandId, skill.key))} />
          </details>
        ))}
      </section>

      <section className="card">
        <h2>Skille Studio</h2>
        <p className="muted">Możesz zmienić instrukcję skilla dla tej marki. Przypisanie do agentów zmienisz w zakładce Zespół.</p>
        {studio.map((skill) => (
          <details key={skill.key} className="skill-card">
            <summary>
              <strong>{skill.name}</strong> {skill.changed && <Badge tone="warn">Zmieniona instrukcja</Badge>}{" "}
              <span className="muted">{skill.summary}</span>
            </summary>
            <p className="muted">Używają: {usedBy(skill.key).join(", ") || "nikt w zespole"}</p>
            <StudioSkillForm skill={skill}
              onSave={async (text) => onChange(await api.setSkillInstructions(brandId, skill.key, text))} />
          </details>
        ))}
      </section>
    </>
  );
}

function StudioSkillForm({ skill, onSave }: { skill: BrandSkill; onSave: (text: string | null) => Promise<void> }) {
  const [text, setText] = useState(skill.instructions);
  const [error, setError] = useState("");
  const save = (value: string | null) => onSave(value).catch((e: Error) => setError(e.message));
  return (
    <>
      <textarea className="instructions" rows={5} maxLength={4000} value={text} aria-label={`Instrukcja: ${skill.name}`}
        onChange={(e) => setText(e.target.value)} />
      <div className="row">
        <Button variant="secondary" disabled={text.trim() === skill.instructions.trim()} onClick={() => save(text)}>
          Zapisz instrukcję
        </Button>
        {skill.changed && (
          <Button variant="quiet" onClick={() => { setText(skill.default_instructions); save(null); }}>Przywróć instrukcję Studio</Button>
        )}
      </div>
      {error && <ErrorNotice message={error} />}
    </>
  );
}

type FormProps = {
  team: TeamMember[];
  nameOf: (key: string) => string;
  initial: CustomSkillInput;
  submitLabel: string;
  onSubmit: (skill: CustomSkillInput) => Promise<void>;
  onCancel?: () => void;
  onDelete?: () => Promise<void>;
};

function CustomSkillForm({ team, nameOf, initial, submitLabel, onSubmit, onCancel, onDelete }: FormProps) {
  const [value, setValue] = useState(initial);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const set = (change: Partial<CustomSkillInput>) => { setValue({ ...value, ...change }); setSaved(false); };

  async function run(action: () => Promise<void>) {
    setError("");
    try {
      await action();
      setSaved(true);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (value.name.trim().length < 2) return setError("Nadaj skillowi nazwę.");
    if (value.instructions.trim().length < 10) return setError("Opisz w instrukcji, jak agent ma działać (min. 10 znaków).");
    run(() => onSubmit(value));
  }

  return (
    <form className="skill-form" onSubmit={submit}>
      <Field label="Nazwa" value={value.name} onChange={(name) => set({ name })} maxLength={60} placeholder="np. Redaktor Superdady" />
      <Field label="Krótko: do czego służy" value={value.summary} onChange={(summary) => set({ summary })} maxLength={200} />
      <Field label="Instrukcja" multiline value={value.instructions} onChange={(instructions) => set({ instructions })}
        maxLength={4000} hint="Treść procedury, np. wklejona z pliku SKILL.md." />
      <fieldset className="skills">
        <legend className="field-label">Którzy agenci go używają?</legend>
        {team.map((member) => (
          <label key={member.agent_key} className="check">
            <input type="checkbox" checked={value.agents.includes(member.agent_key)}
              onChange={() => set({ agents: value.agents.includes(member.agent_key)
                ? value.agents.filter((key) => key !== member.agent_key) : [...value.agents, member.agent_key] })} />
            <span>{nameOf(member.agent_key)}</span>
          </label>
        ))}
      </fieldset>
      <div className="row">
        <Button type="submit">{submitLabel}</Button>
        {onCancel && <Button variant="quiet" onClick={onCancel}>Anuluj</Button>}
        {onDelete && (confirming ? (
          <>
            <span>Usunąć skill?</span>
            <Button variant="secondary" onClick={() => run(onDelete)}>Tak, usuń</Button>
            <Button variant="quiet" onClick={() => setConfirming(false)}>Nie</Button>
          </>
        ) : <Button variant="quiet" onClick={() => setConfirming(true)}>Usuń</Button>)}
        {saved && !onCancel && <span className="status-ok" role="status">Zapisano</span>}
      </div>
      {error && <ErrorNotice message={error} />}
    </form>
  );
}

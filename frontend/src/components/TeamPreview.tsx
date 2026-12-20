import { useCatalog } from "../catalog";

/** Lista agentów pogrupowana według etapów pracy. */
export function TeamPreview({ keys }: { keys: string[] }) {
  const { agents, groups } = useCatalog();
  const chosen = agents.filter((agent) => keys.includes(agent.key));

  return (
    <div className="team-preview">
      {groups.map((group) => {
        const members = chosen.filter((agent) => agent.group === group.key);
        if (members.length === 0) return null;
        return (
          <section key={group.key}>
            <h3>{group.name}</h3>
            <ul>
              {members.map((agent) => (
                <li key={agent.key}>
                  <strong>{agent.name}</strong>
                  <span>{agent.duty}</span>
                </li>
              ))}
            </ul>
          </section>
        );
      })}
    </div>
  );
}

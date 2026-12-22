import type { Agent, OwnTask, TeamMember } from "./types";

/** Miejsce własnego agenta w pracy nad szkicem i grupa, w której widać go w Załodze. */
export const OWN_TASKS: Record<OwnTask, { name: string; hint: string; group: string }> = {
  check: { name: "Sprawdza szkice", hint: "Ocenia każdy nowy szkic (o jedną ocenę AI więcej na szkic). Jego uwagi wstrzymują akceptację automatyczną.", group: "control" },
  author: { name: "Pisze szkice", hint: "Wybierasz go przy zlecaniu szkicu. Bez wyboru pisze Scenarzysta albo Copywriter.", group: "concept" },
};

/** Własny agent marki w tej samej postaci co rola z katalogu. */
export const ownAgent = (member: TeamMember, task: OwnTask): Agent => ({
  key: member.agent_key, name: member.name, group: OWN_TASKS[task].group, duty: member.duty, example: "", core: false,
  formats: [], skills: [], when_needed: "", instructions: member.instructions ?? "",
});

export const memberName = (member: TeamMember, agents: Agent[]) =>
  member.name || (agents.find((agent) => agent.key === member.agent_key)?.name ?? member.agent_key);

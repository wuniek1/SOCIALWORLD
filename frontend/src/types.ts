export type Option = { key: string; name: string; hint: string };
export type Step = { key: string; name: string; summary: string };
export type Group = { key: string; name: string };

export type Agent = {
  key: string;
  name: string;
  name_en: string;
  group: string;
  duty: string;
  example: string;
  core: boolean;
  formats: string[];
  collaboration: string;
  skills: string[];
  when_needed: string;
};

export type Skill = { key: string; name: string; summary: string; agents: string[] };

export type Provider = {
  key: string;
  name: string;
  category: string;
  gives: string;
  needs: string;
  help_url: string;
  required: boolean;
  available: boolean;
};

export type Catalog = {
  steps: Step[];
  platforms: Option[];
  formats: Option[];
  languages: Option[];
  tones: Option[];
  groups: Group[];
  agents: Agent[];
  skills: Skill[];
  collaboration: Record<string, string>;
  models: Record<string, string>;
  providers: Provider[];
  provider_categories: Record<string, string>;
};

export type BrandInput = {
  name: string;
  niche: string;
  audience: string;
  market: string;
  language: string;
  tone: string;
  voice_do: string;
  voice_avoid: string;
  colors: Record<string, string>;
  platforms: string[];
  formats: string[];
};

export type StepProgress = Step & { state: "done" | "todo" | "planned"; planned_in: string | null };

export type Brand = BrandInput & { id: string; progress: StepProgress[] };

export type TeamMember = {
  id: number;
  agent_key: string;
  enabled: boolean;
  model: string;
  collaboration: string;
  skills: string[];
  origin: string;
};

export type MemoryEntry = {
  id: number;
  kind: "rule" | "example" | "insight";
  text: string;
  source: string;
  status: "active" | "off";
};

export type IntegrationStatus = {
  provider: string;
  status: "not_connected" | "unchecked" | "connected" | "error";
  message: string;
  hint: string;
  checked_at: string | null;
};

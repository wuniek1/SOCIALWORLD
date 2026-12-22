export type Option = { key: string; name: string; hint: string };
export type Step = { key: string; name: string; summary: string };
export type Group = { key: string; name: string };

export type Agent = {
  key: string;
  name: string;
  group: string;
  duty: string;
  example: string;
  core: boolean;
  formats: string[];
  skills: string[];
  when_needed: string;
  instructions: string;
};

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

export type PlatformData = { key: string; source: string; automatic: boolean; note: string };

export type Catalog = {
  version: string;
  platform_data: PlatformData[];
  steps: Step[];
  platforms: Option[];
  formats: Option[];
  languages: Option[];
  tones: Option[];
  groups: Group[];
  agents: Agent[];
  collaboration: Record<string, string>;
  collaborative: string[];
  models: Record<string, string>;
  providers: Provider[];
  provider_categories: Record<string, string>;
  fonts: string[];
  layouts: Option[];
  /** Kreator nowej marki: nazwa, hasło i szacowany koszt [od, do] w USD. */
  first_wave: { name: string; motto: string; cost_usd: [number, number]; feelings: Option[]; max_feelings: number };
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

export type Brief = {
  idea: string; audience: string; edge: string; name: string; feelings: string[]; market: string; language: string;
};
export type NameIdea = { name: string; why: string };
export type Look = {
  heading_font: string; body_font: string; graphic_layout: string; caption_style: string; motion_style: string; style_note: string;
};
export type Direction = Look & {
  title: string; idea: string; why: string; tagline: string; headline: string; niche: string; audience: string; tone: string;
  voice_do: string[]; voice_avoid: string[]; primary: string; secondary: string; accent: string;
};
export type Crew = {
  agents: { agent: string; note: string; skills: string[] }[];
  skills: { name: string; summary: string; instructions: string; agents: string[] }[];
  rules: string[];
  segments: SegmentInput[];
  focus: string;
};
/** Wybór użytkownika w kreatorze; `step` i `direction` pamięta tylko ekran, żeby wrócić w to samo miejsce. */
export type BrandChoice = Look & { brand: BrandInput; tagline: string; mark?: string; logo_layout?: string; direction: number; step: number };
export type DraftStage = "directions" | "names" | "crew";
export type BrandDraft = {
  id: string;
  status: "working" | "ready" | "failed";
  stage: DraftStage;
  error: string;
  brief: Brief;
  proposals: {
    directions: Direction[]; names: NameIdea[]; formats: string[]; platforms: string[]; channels_why: string;
    trends: { text: string; url: string }[];
  } | null;
  choice: BrandChoice | null;
  crew: Crew | null;
  researched: boolean;
  cost_usd: number;
};
export type DraftEntry = { id: string; status: BrandDraft["status"]; title: string; updated_at: string };

export type AccountInput = { platform: string; address: string };

export type StepProgress = Step & { state: "done" | "todo" };

/** Logo do pokazania przy nazwie; `whole` zawiera już nazwę i ją zastępuje. */
export type BrandEmblem = { kind: LogoKind; whole: boolean; version: number };
export type Brand = BrandInput & { id: string; progress: StepProgress[]; logo: BrandEmblem | null };

/** Własny agent sprawdza każdy szkic albo pisze szkice, które mu zlecisz. */
export type OwnTask = "check" | "author";
export type OwnAgentInput = { name: string; duty: string; task: OwnTask; instructions: string };

export type TeamMember = {
  id: number;
  agent_key: string;
  /** Nazwa, zadanie i miejsce w pracy: tylko u własnych agentów marki. */
  name: string;
  duty: string;
  task: OwnTask | "";
  enabled: boolean;
  model: string;
  collaboration: string;
  skills: string[];
  instructions: string | null;
  origin: string;
};

export type MemoryEntry = {
  id: number;
  kind: "rule" | "example" | "insight" | "way" | "liked" | "disliked";
  text: string;
  reason: string | null;
  source: string;
  status: "active" | "off" | "proposed" | "rejected";
  evidence: number | null;
};

export type IntegrationStatus = {
  provider: string;
  status: "not_connected" | "unchecked" | "connected" | "error";
  message: string;
  hint: string;
  checked_at: string | null;
};

export type Channel = {
  id: number;
  platform: string;
  role: "own" | "competitor";
  external_id: string;
  handle: string;
  title: string;
  thumbnail_url: string;
  subscribers: number | null;
  views: number;
  video_count: number;
  synced_at: string | null;
  error: string;
  /** Konto połączone do publikacji przez Zernio; puste, gdy publikujesz sam. */
  zernio_id: string;
  zernio_name: string;
};

/** Konto do wyboru: połączone wcześniej w Zernio. */
export type RemoteAccount = { id: string; name: string; username: string };
export type LoginState = {
  status: "awaiting_authorization" | "awaiting_selection" | "connected" | "failed" | "expired";
  error: string;
  options: { id: string; name: string; kind: string }[];
};

/** Przebieg liczby obserwujących (90 dni), zmiana w procentach (30 dni) i liczba materiałów (30 dni). */
export type ChannelTrend = { history: number[]; growth: number | null; recent: number };

export type VideoRow = {
  id: string;
  title: string;
  url: string;
  thumbnail_url: string;
  published_at: string;
  is_short: boolean;
  duration_s: number;
  kind: string;
  views: number | null;
  likes: number | null;
  comments: number | null;
  shares: number | null;
  views_per_day: number | null;
  engagement: number | null;
  vs_median: number | null;
};

export type DiscoveryProfile = {
  phrases: string[];
  region: string;
  language: string;
  period_days: number;
  video_format: "any" | "short" | "long";
  min_subscribers: number;
  max_subscribers: number;
  last_run_at: string | null;
  youtube_cost: number;
};

export type Candidate = {
  id: number;
  platform: string;
  external_id: string;
  title: string;
  handle: string;
  url: string;
  thumbnail_url: string;
  followers: number | null;
  reach_ratio: number | null;
  best_content_title: string;
  best_content_url: string;
  best_content_views: number | null;
  content_types: string[];
  reason: string;
  source: "web" | "youtube" | "web+youtube";
};

export type SearchResult = { candidates: Candidate[]; notes: string[] };

export type ReportSummary = {
  id: number;
  title: string;
  created_at: string;
  status: "running" | "done" | "failed";
  error: string;
  summary: string;
};

export type ReportContent = {
  summary: string;
  trend_of_day: string;
  topics: { title: string; facts: string; source: string; url: string; date: string; reach: string; idea: string }[];
  findings: { title: string; detail: string }[];
  trends: {
    name: string; description: string; momentum: "rośnie" | "szczyt" | "słabnie"; evidence: string[]; links: string[];
    fit: number; how_to_use: string;
  }[];
  competitors: { name: string; platform: string; strength: string; lesson: string }[];
  gaps: string[];
  formats: { format: string; why: string }[];
  ideas: { title: string; hook: string; format: string; platform: string }[];
  next_steps: string[];
  reminders: string[];
};

/** Podłączone źródła danych: od nich zależy, które konta da się odświeżyć. */
export type DataSources = { youtube: boolean; apify: boolean };

export type TopicSettings = { weekly: boolean; weekday: number; time: string; focus: string };

export type TopicRun = {
  id: number;
  trigger: "manual" | "schedule";
  status: "running" | "done" | "failed";
  market_summary: string;
  notes: string[];
  error: string;
  started_at: string;
  finished_at: string | null;
};

export type TopicStatus = "new" | "saved" | "production" | "dismissed";

export type Topic = {
  id: number;
  title: string;
  summary: string;
  why_now: string;
  category: string;
  score: number;
  score_parts: { momentum: number; reach: number; fit: number; freshness: number };
  sources: { title: string; publisher: string; url: string; date: string }[];
  idea: { format: string; platform: string; hook: string };
  verification: "potwierdzony" | "częściowo" | "niepotwierdzony" | "brak weryfikacji";
  verification_note: string;
  status: TopicStatus;
  created_at: string;
};

export type BudgetState = "no_limit" | "ok" | "warning" | "exceeded";
export type CostLine = { key: string; name: string; spent: number };
export type CostSummary = {
  month: string;
  total: number;
  brands: { id: string; name: string; spent: number; budget: number | null; state: BudgetState }[];
  providers: CostLine[];
  purposes: CostLine[];
  youtube_units_today: number;
};
export type PriceRow = { key: string; label: string; unit: string; default: number; usd: number; changed: boolean };
export type PriceList = { checked_on: string; prices: PriceRow[] };

export type VoiceSettings = {
  stability: number;
  similarity_boost: number;
  style: number;
  speed: number;
  use_speaker_boost: boolean;
};
export type VoicePreset = { key: string; label: string; description: string; settings: VoiceSettings };
export type TextCase = "auto" | "upper" | "normal";
export type Tuning = {
  text_scale: number;
  headline_case: TextCase;
  shade: number;
  caption_scale: number;
  caption_case: TextCase;
  motion_speed: number;
  screen_text: boolean;
  punch_cuts: boolean;
};
export type DesignProposal = {
  graphic_layout: string;
  caption_style: string;
  motion_style: string;
  tuning: Tuning;
  reason: string;
  model: string;
};
export type StyleOption = { key: string; label: string; description: string };
export type LogoKind = "main" | "dark" | "icon";
/** whole: logotyp, w którym cała nazwa jest znakiem, więc nie ma układu do wyboru. */
export type LogoMark = {
  id: string; title: string; idea: string; source: string; whole: boolean;
  /** Ocena jurora; weak: poniżej progu, aside: czeka w zwiniętej liście, past: z wcześniejszej rundy. Logo po poprawce nie ma oceny. */
  score: number | null; reason: string; weak: boolean; aside: boolean; past: boolean;
};
/** Wybrany znak (pusty: sama nazwa) i jego ustawienie względem nazwy. */
export type LogoChoice = { mark: string; layout: string };
export type LogoProject = {
  status: "working" | "ready";
  error: string;
  artist: "claude" | "openai" | "recraft";
  marks: LogoMark[];
  layouts: { key: string; name: string }[];
  round_usd: number;
  refine_usd: number;
  /** Style do wyboru przed rundą; puste, gdy nie rysuje Recraft. */
  styles: { key: string; name: string; hint: string }[];
};
export type FontRole = "heading" | "body";
export type Branding = {
  colors: Record<string, string>;
  logos: { kind: LogoKind; label: string; present: boolean; vector: boolean }[];
  fonts: { role: FontRole; label: string; name: string; own_file: boolean }[];
  font_choices: string[];
  voice: { id: string; name: string; settings: VoiceSettings; presets: VoicePreset[] };
  style: { note: string; images: string[]; max_images: number };
  caption_style: string;
  caption_styles: StyleOption[];
  graphic_layout: string;
  graphic_layouts: StyleOption[];
  motion_style: string;
  motion_styles: StyleOption[];
  tuning: Tuning;
};
export type Voice = { id: string; name: string; description: string };

export type MediaKind = "image" | "video" | "audio" | "document";
export type MediaAsset = {
  id: number;
  kind: MediaKind;
  filename: string;
  size: number;
  width: number | null;
  height: number | null;
  description: string;
  tags: string[];
  created_at: string;
};
export type MediaLibrary = {
  assets: MediaAsset[];
  kinds: { key: MediaKind; name: string; count: number }[];
  total_size: number;
  free_space: number;
  accept: string[];
};

export type ImportResult = { brand_id: string; name: string; notes: string[] };
export type TransferPreview = {
  summary: {
    brand: BrandInput;
    team: { key: string; name: string; custom_instructions: boolean }[];
    memory: string[];
    channels: { platform: string; role: string; address: string }[];
    fonts: string[];
  };
  notes: string[];
};

export type BrandSkill = {
  key: string;
  name: string;
  summary: string;
  instructions: string;
  default_instructions: string;
  custom: boolean;
  changed: boolean;
  agents: string[];
};
export type CustomSkillInput = { name: string; summary: string; instructions: string; agents: string[] };

export type RefreshSettings = {
  days: number[];
  time: string;
  last_run_at: string | null;
  last_result: string;
};
export type AppNotification = {
  id: number;
  brand_id: string;
  brand: string;
  kind: "report" | "topics" | "refresh" | "production" | "publishing" | "lessons";
  tone: "ok" | "error";
  title: string;
  body: string;
  link: string;
  read: boolean;
  created_at: string;
};
export type NotificationFeed = { items: AppNotification[]; unread: number };

export type StepKey = "brand" | "analysis" | "topics" | "production" | "publishing";
export type WaveState = "done" | "todo" | "running" | "waiting" | "error";
export type WaveStep = { key: StepKey; name: string; state: WaveState; detail: string; running: number; link: string };
export type FlowEntry = { module: StepKey; title: string; detail: string; link: string; at: string | null; count: number };
export type CalendarEvent = {
  kind: "publish" | "production" | "auto" | "decision";
  title: string;
  start: string;
  minutes: number;
  detail: string;
  link: string;
  publication: number | null;
};
export type SterPlan = {
  command: string;
  title: string;
  brief: string;
  format: string;
  platform: string;
  segment_id: number | null;
  segment: string;
  publish_at: string | null;
  steps: { agent: string; task: string }[];
};
export type BrandOverview = {
  week: string;
  wave: WaveStep[];
  running: FlowEntry[];
  waiting: FlowEntry[];
  errors: FlowEntry[];
  calendar: CalendarEvent[];
};

export type Scene = { time: string; visual: string; voice: string; on_screen: string };
export type Slide = { headline: string; body: string };
export type Draft = {
  hook: string;
  script: Scene[];
  slides: Slide[];
  caption: string;
  hashtags: string[];
  cta: string;
  materials: number[];
  notes: string;
};
export type ReviewCheck = {
  agent: string;
  name: string;
  model?: string;
  passed: boolean;
  score: number;
  summary: string;
  issues: string[];
};
export type ProductionImage = {
  id: number;
  index: number;
  status: "generating" | "done" | "failed";
  error: string;
  prompt: string;
  motion: string;
  motion_clip: string;
  motion_status: "" | "generating" | "done" | "failed";
  motion_error: string;
  updated_at: string;
};
export type DraftReview = {
  passed?: boolean;
  score?: number;
  summary?: string;
  issues?: string[];
  checks?: ReviewCheck[];
};
export type ProductionItem = {
  id: number;
  topic_id: number | null;
  title: string;
  brief: string;
  format: string;
  platform: string;
  status: "generating" | "to_approve" | "approved" | "failed";
  error: string;
  author: string;
  author_name: string;
  author_model: string;
  content: Draft;
  review: DraftReview;
  alternative: { content?: Draft; review?: DraftReview } | null;
  feedback: string[];
  direction: { idea?: string; form?: string };
  subjects: number[];
  edited: boolean;
  auto_approved: boolean;
  updated_at: string;
  images: ProductionImage[];
  video: ProductionVideo | null;
  recordings: Record<string, Recording> | null;
  reviews: Record<ReviewKind, VisualReview | null>;
};
export type ImageQuality = "medium" | "high";
export type ReviewKind = "graphics" | "video";
export type VisualReview = {
  status: "generating" | "done" | "failed";
  error: string;
  score: number;
  summary: string;
  issues: { target: number | null; problem: string; fix: string; prompt: string }[];
  outdated: boolean;
  updated_at: string;
};
/** Fragment własnego nagrania w scenie rolki (sekundy). sound: słychać nagranie zamiast lektora. */
export type Recording = { asset_id: number; start: number; end: number; sound: boolean };
export type VideoScene = {
  index: number;
  voice: string;
  visual: string;
  source: "ai" | "material";
  recording: Recording | null;
  frame: boolean;
  duration: number;
  status: "pending" | "done" | "failed";
  error: string;
};
export type ProductionVideo = {
  id: number;
  status: "generating" | "done" | "failed";
  stage: string;
  error: string;
  scenes: VideoScene[];
  duration: number;
  ready: boolean;
  updated_at: string;
  music_note: string;
  edited: boolean;
  edit_ready: boolean;
};
/** Montaż rolki: czasy w sekundach, miejsca i rozmiary w ułamkach kadru. Opis pól: `services/editing.py`. */
export type EditClip = {
  id: string; source: string; start: number; length: number; zoom: number; x: number; y: number;
  effect: string; motion: string; transition: string; volume: number;
};
export type EditSpeech = { id: string; clip: string; at: number; start: number; end: number; text: string };
export type EditLayer = {
  id: string; kind: "text" | "image" | "video"; clip: string; at: number; length: number | null; x: number; y: number;
  width: number; opacity: number; enter: string; source: string; start: number; frame: string; effect: string;
  volume: number; text: string; look: string; size: number; color: string;
};
export type VideoEdit = {
  clips: EditClip[]; voice: EditSpeech[]; layers: EditLayer[]; captions: { on: boolean; style: string };
  voice_volume: number; music: { source: string; volume: number };
};
export type EditCaption = { start: number; end: number; text: string; active: number | null };
export type EditOption = { key: string; name: string };
export type EditPresets = {
  effects: (EditOption & { matrix: number[] })[];
  frames: (EditOption & { border: number; radius: number; square: boolean })[];
  motions: EditOption[]; transitions: EditOption[]; entrances: EditOption[]; looks: EditOption[]; colors: EditOption[];
  caption_styles: EditOption[];
  timing: { transition: number; entrance: number; slide: number; drift: number; cut_after: number; cut_every: number; punch_in: number };
};
export type OpenedEdit = {
  title: string; size: [number, number]; caption_top: number; edit: VideoEdit; edited: boolean; ready: boolean;
  captions: EditCaption[]; words: { text: string; start: number; end: number }[]; presets: EditPresets; music: boolean; logo: boolean;
  scenes: number;
};
export type EditSource = {
  source: string; kind: "image" | "video" | "audio"; duration: number | null; sound: boolean; gain: number; ready: boolean;
  ratio: number | null;
};
export type VideoQuality = "std" | "pro";
export type VideoQuote = {
  lines: { label: string; usd: number | null; note?: string }[];
  total: number;
  quality: VideoQuality;
  all_ai: boolean;
};
export type ProductionOverview = {
  items: ProductionItem[];
  waiting_topics: Topic[];
  approval: "manual" | "auto";
  video_quality: VideoQuality;
  stats: { approved: number; without_changes: number };
};
export type ProjectInput = {
  title: string; brief: string; format: string; platform: string; topic_id?: number; segment_id?: number | null;
  author?: string;
};
export type AdTargeting = Record<string, string | string[]>;
export type Segment = {
  id: number;
  name: string;
  persona: string;
  age_min: number | null;
  age_max: number | null;
  genders: string[];
  locations: string[];
  interests: string[];
  pains: string[];
  motivations: string[];
  platforms: string[];
  angles: string[];
  exclusions: string[];
  priority: number;
  source: "user" | "agent" | "import" | "first_wave";
  status: "active" | "proposed";
  targeting: { meta: AdTargeting; tiktok: AdTargeting; hint: string };
};
export type SegmentInput = Omit<Segment, "id" | "source" | "status" | "targeting">;

export type Publication = {
  id: number;
  item_id: number;
  title: string;
  format: string;
  platform: string;
  channel_id: number | null;
  /** Serwis i konto, np. „Instagram, @marka”. */
  place: string;
  scheduled_at: string;
  status: "planned" | "published" | "skipped";
  overdue: boolean;
  post_url: string;
  published_at: string | null;
  caption: string;
  /** Wysyłka przez Zernio: pusta, gdy publikujesz sam. */
  delivery: "" | "sending" | "waiting" | "draft" | "failed";
  delivery_error: string;
  delivery_when: "now" | "scheduled" | null;
  /** Jest połączone konto, na które Studio może opublikować ten materiał. */
  connected: boolean;
};
export type DeliveryPreview = {
  account: string;
  username: string;
  caption: string;
  kind: "photo" | "video";
  media: string[];
  tiktok_privacy: Option[];
  can_schedule: boolean;
};
export type DeliveryConsent = {
  when: "now" | "scheduled";
  ai_label: boolean;
  visibility: "public" | "unlisted" | "private";
  made_for_kids: boolean;
  privacy: string;
  comments: boolean;
  duet: boolean;
  stitch: boolean;
  commercial: "none" | "brand_organic" | "brand_content";
};
export type PublishingOverview = {
  items: Publication[];
  ready: { id: number; title: string; format: string; platform: string }[];
  accounts: Record<string, { id: number; title: string }[]>;
};
export type PublicationMetrics = { views?: number | null; likes?: number | null; comments?: number | null;
  shares?: number | null; saves?: number | null };
export type PublicationResult = {
  id: number;
  item_id: number;
  title: string;
  format: string;
  platform: string;
  place: string;
  post_url: string;
  published_at: string | null;
  source: "account" | "zernio" | "manual";
  metrics: PublicationMetrics;
  vs_median: number | null;
  engagement: number | null;
  hook: string;
};

export type Partner = {
  id: number;
  name: string;
  kind: string;
  platform: string;
  url: string;
  thumbnail_url: string;
  followers: number | null;
  niche: string;
  email: string;
  stage: string;
  segment_ids: number[];
  fit_score: number | null;
  fit_reason: string;
  ideas: string[];
  notes: string;
  last_contact: string | null;
};
export type PartnerInput = Omit<Partner, "id" | "thumbnail_url" | "fit_score" | "fit_reason" | "ideas">;
export type PartnersOverview = {
  partners: Partner[];
  stages: Record<string, string>;
  kinds: Record<string, string>;
  candidates: Pick<Candidate, "id" | "title" | "platform" | "followers" | "url" | "thumbnail_url" | "reason">[];
};

export type WelcomeBrand = {
  id: string; name: string; niche: string; color: string; logo: BrandEmblem | null; wave: { name: string; state: WaveState }[];
  waiting: number; running: number;
};
export type Welcome = {
  name: string;
  brands: WelcomeBrand[];
  waiting: (FlowEntry & { brand_id: string; brand: string })[];
  upcoming: { brand_id: string; brand: string; title: string; place: string; start: string; link: string }[];
};

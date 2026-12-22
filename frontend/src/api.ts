import type {
  EditCaption, EditSource, OpenedEdit, VideoEdit,
  AccountInput, BrandChoice, BrandDraft, Brief, Crew, DraftEntry, BrandOverview, Draft, SterPlan, Welcome, NotificationFeed, ProductionItem, ProductionOverview, ProjectInput, RefreshSettings, Brand, BrandInput, BrandSkill, Branding, CustomSkillInput, CostSummary, FontRole, ImportResult, LogoChoice, LogoKind, LogoProject, MediaAsset, MediaKind, MediaLibrary, PriceList, ReportContent, ReportSummary, Topic, TopicRun, TopicSettings, TopicStatus, Candidate, Catalog, Channel, ChannelTrend, DeliveryConsent, DeliveryPreview, DiscoveryProfile, IntegrationStatus, LoginState, MemoryEntry, RemoteAccount, SearchResult,
  TeamMember, TransferPreview, OwnAgentInput, PartnerInput, PartnersOverview, PublicationMetrics, PublicationResult, Segment, SegmentInput, PublishingOverview, ReviewKind, ImageQuality, Recording, Tuning, VoiceSettings, DesignProposal, VideoQuality, VideoQuote, VideoRow, Voice,
} from "./types";

export class ApiError extends Error {}

function describe(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item) => String(item?.msg ?? "").replace(/^Value error, /, ""))
      .filter(Boolean)
      .join(" ");
  }
  return "Coś poszło nie tak. Spróbuj ponownie.";
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, {
      ...init,
      headers: init?.body instanceof FormData ? init.headers : { "Content-Type": "application/json", ...init?.headers },
    });
  } catch {
    throw new ApiError("Brak połączenia ze Studio. Sprawdź, czy okno programu jest otwarte.");
  }
  if (response.status === 204) return undefined as T;
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new ApiError(describe(body.detail));
  return body as T;
}

/** Odpowiedź binarna (np. próbka audio) jako adres do odtworzenia w przeglądarce. */
async function requestBlobUrl(path: string, init: RequestInit): Promise<string> {
  let response: Response;
  try {
    response = await fetch(path, { ...init, headers: { "Content-Type": "application/json" } });
  } catch {
    throw new ApiError("Brak połączenia ze Studio. Sprawdź, czy okno programu jest otwarte.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new ApiError(describe(body.detail));
  }
  return URL.createObjectURL(await response.blob());
}

/** Czyje jest logo: marki albo szkicu marki z First Wave. */
export type LogoOwner = `/api/brands/${string}` | `/api/first-wave/${string}`;

const upload = (file: File): RequestInit => {
  const form = new FormData();
  form.append("file", file);
  return { method: "PUT", body: form, headers: {} };
};

const editUrl = (brand: string, item: number) => `/api/brands/${brand}/production/${item}/video/edit`;

const json = (method: string, data?: unknown): RequestInit => ({
  method,
  body: data === undefined ? undefined : JSON.stringify(data),
});

/** Wgrywanie z postępem (fetch nie podaje postępu wysyłania). */
function sendWithProgress<T>(path: string, file: File, onProgress: (share: number) => void): Promise<T> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const form = new FormData();
    form.append("file", file);
    xhr.open("POST", path);
    xhr.upload.onprogress = (event) => event.lengthComputable && onProgress(event.loaded / event.total);
    xhr.onerror = () => reject(new ApiError("Brak połączenia ze Studio. Sprawdź, czy okno programu jest otwarte."));
    xhr.onload = () => {
      let body: { detail?: unknown } = {};
      try {
        body = JSON.parse(xhr.responseText);
      } catch {
        /* odpowiedź bez treści */
      }
      if (xhr.status >= 200 && xhr.status < 300) resolve(body as T);
      else reject(new ApiError(describe(body.detail)));
    };
    xhr.send(form);
  });
}

export const api = {
  catalog: () => request<Catalog>("/api/catalog"),
  starterTeam: (formats: string[]) =>
    request<string[]>(`/api/catalog/starter-team?formats=${encodeURIComponent(formats.join(","))}`),

  brands: () => request<Brand[]>("/api/brands"),
  brand: (id: string) => request<Brand>(`/api/brands/${id}`),
  createBrand: (data: BrandInput, accounts: AccountInput[]) =>
    request<Brand>("/api/brands", json("POST", { ...data, accounts })),
  brandDrafts: () => request<DraftEntry[]>("/api/first-wave"),
  brandDraft: (id: string) => request<BrandDraft>(`/api/first-wave/${id}`),
  startBrandDraft: (brief: Brief) => request<BrandDraft>("/api/first-wave", json("POST", brief)),
  keepChoice: (id: string, choice: BrandChoice) =>
    request<BrandDraft>(`/api/first-wave/${id}/choice`, json("PUT", { choice })),
  proposeDirections: (id: string, brief: Brief) =>
    request<BrandDraft>(`/api/first-wave/${id}/directions`, json("POST", brief)),
  proposeNames: (id: string) => request<BrandDraft>(`/api/first-wave/${id}/names`, json("POST")),
  proposeCrew: (id: string, choice: BrandChoice) => request<BrandDraft>(`/api/first-wave/${id}/crew`, json("POST", choice)),
  createFromDraft: (id: string, choice: BrandChoice, crew: Crew | null) =>
    request<{ brand_id: string }>(`/api/first-wave/${id}/create`, json("POST", crew ? { choice, crew } : { choice })),
  discardDraft: (id: string) => request<void>(`/api/first-wave/${id}`, json("DELETE")),
  lookPreviewUrl: (look: { primary: string; secondary: string; accent: string; font: string; layout: string; headline: string }) =>
    `/api/first-wave/preview?${new URLSearchParams(look)}`,
  fontUrl: (name: string, role: FontRole) => `/api/catalog/fonts/${encodeURIComponent(name)}/${role}`,

  updateBrand: (id: string, data: BrandInput) => request<Brand>(`/api/brands/${id}`, json("PUT", data)),

  team: (id: string) => request<TeamMember[]>(`/api/brands/${id}/team`),
  addAgent: (id: string, agent: string) => request<TeamMember>(`/api/brands/${id}/team/${agent}`, json("POST")),
  addOwnAgent: (id: string, data: OwnAgentInput) => request<TeamMember>(`/api/brands/${id}/team`, json("POST", data)),
  editOwnAgent: (id: string, agent: string, data: OwnAgentInput) =>
    request<TeamMember>(`/api/brands/${id}/team/${agent}`, json("PUT", data)),
  deleteOwnAgent: (id: string, agent: string) => request<void>(`/api/brands/${id}/team/${agent}`, json("DELETE")),
  updateAgent: (id: string, agent: string, change: Partial<TeamMember>) =>
    request<TeamMember>(`/api/brands/${id}/team/${agent}`, json("PATCH", change)),
  resetAgent: (id: string, agent: string) =>
    request<TeamMember>(`/api/brands/${id}/team/${agent}/reset`, json("POST")),

  memory: (id: string) => request<MemoryEntry[]>(`/api/brands/${id}/memory`),
  addMemory: (id: string, kind: MemoryEntry["kind"], text: string, reason = "") =>
    request<MemoryEntry>(`/api/brands/${id}/memory`, json("POST", { kind, text, reason })),
  setMemory: (id: string, entry: number, status: MemoryEntry["status"]) =>
    request<MemoryEntry>(`/api/brands/${id}/memory/${entry}`, json("PATCH", { status })),
  deleteMemory: (id: string, entry: number) =>
    request<void>(`/api/brands/${id}/memory/${entry}`, json("DELETE")),

  channels: (id: string, role?: "own" | "competitor") =>
    request<Channel[]>(`/api/brands/${id}/channels${role ? `?role=${role}` : ""}`),
  addChannel: (id: string, address: string, role: string, platform = "", name = "") =>
    request<Channel>(`/api/brands/${id}/channels`, json("POST", { address, role, platform: platform || null, name })),
  channelTrends: (id: string) => request<Record<number, ChannelTrend>>(`/api/brands/${id}/channels/trends`),
  syncChannels: (id: string, role: "own" | "competitor", ids: number[]) =>
    request<{ notes: string[] }>(`/api/brands/${id}/channels/sync?role=${role}`, json("POST", { ids })),
  removeChannels: (id: string, ids: number[]) => request<void>(`/api/brands/${id}/channels/remove`, json("POST", { ids })),
  syncChannel: (id: string, channel: number) =>
    request<Channel>(`/api/brands/${id}/channels/${channel}/sync`, json("POST")),
  remoteAccounts: (id: string, channel: number) => request<RemoteAccount[]>(`/api/brands/${id}/channels/${channel}/connection`),
  linkAccount: (id: string, channel: number, account: string) =>
    request<Channel>(`/api/brands/${id}/channels/${channel}/connection`, json("PUT", { account_id: account })),
  disconnectAccount: (id: string, channel: number) =>
    request<Channel>(`/api/brands/${id}/channels/${channel}/connection`, json("DELETE")),
  startLogin: (id: string, channel: number) =>
    request<{ id: string; url: string }>(`/api/brands/${id}/channels/${channel}/connection/login`, json("POST")),
  loginState: (id: string, channel: number, login: string) =>
    request<LoginState>(`/api/brands/${id}/channels/${channel}/connection/login/${login}`),
  chooseLoginOption: (id: string, channel: number, login: string, option: string) =>
    request<LoginState>(`/api/brands/${id}/channels/${channel}/connection/login/${login}`, json("POST", { option_id: option })),
  videos: (id: string, channel: number) => request<VideoRow[]>(`/api/brands/${id}/channels/${channel}/videos`),

  discovery: (id: string) => request<DiscoveryProfile>(`/api/brands/${id}/discovery`),
  saveDiscovery: (id: string, profile: Omit<DiscoveryProfile, "last_run_at" | "youtube_cost">) =>
    request<DiscoveryProfile>(`/api/brands/${id}/discovery`, json("PUT", profile)),
  runDiscovery: (id: string) => request<SearchResult>(`/api/brands/${id}/discovery/run`, json("POST")),
  clearDiscovery: (id: string) => request<void>(`/api/brands/${id}/discovery/results`, json("DELETE")),
  discoveryResults: (id: string) => request<Candidate[]>(`/api/brands/${id}/discovery/results`),
  dismissCandidate: (id: string, platform: string, channel: string) =>
    request<void>(`/api/brands/${id}/discovery/dismiss/${platform}/${encodeURIComponent(channel)}`, json("POST")),

  reports: (id: string) => request<ReportSummary[]>(`/api/brands/${id}/reports`),
  report: (id: string, report: number) => request<ReportContent>(`/api/brands/${id}/reports/${report}`),
  createReport: (id: string) => request<ReportSummary>(`/api/brands/${id}/reports`, json("POST")),
  deleteReport: (id: string, report: number) => request<void>(`/api/brands/${id}/reports/${report}`, json("DELETE")),
  reportPdfUrl: (id: string, report: number) => `/api/brands/${id}/reports/${report}/pdf`,

  topicSettings: (id: string) => request<TopicSettings>(`/api/brands/${id}/topics/settings`),
  saveTopicSettings: (id: string, settings: TopicSettings) =>
    request<TopicSettings>(`/api/brands/${id}/topics/settings`, json("PUT", settings)),
  runTopics: (id: string) => request<TopicRun>(`/api/brands/${id}/topics/run`, json("POST")),
  latestTopicRun: (id: string) => request<TopicRun | null>(`/api/brands/${id}/topics/runs/latest`),
  branding: (id: string) => request<Branding>(`/api/brands/${id}/branding`),
  saveBranding: (id: string, style: { colors: Record<string, string>; heading_font: string; body_font: string }) =>
    request<Branding>(`/api/brands/${id}/branding`, json("PUT", style)),
  uploadLogo: (id: string, kind: LogoKind, file: File) =>
    request<Branding>(`/api/brands/${id}/branding/logos/${kind}`, upload(file)),
  deleteLogo: (id: string, kind: LogoKind) => request<Branding>(`/api/brands/${id}/branding/logos/${kind}`, json("DELETE")),
  logoUrl: (id: string, kind: LogoKind, version: number) => `/api/brands/${id}/branding/logos/${kind}?v=${version}`,
  logoProject: (owner: LogoOwner) => request<LogoProject>(`${owner}/logo`),
  proposeLogos: (owner: LogoOwner, style?: string) => request<LogoProject>(`${owner}/logo`, json("POST", { style })),
  refineLogo: (owner: LogoOwner, mark: string, note: string) =>
    request<LogoProject>(`${owner}/logo/refine`, json("POST", { mark, note })),
  logoPreviewUrl: (owner: LogoOwner, kind: LogoKind | "graphic", choice: LogoChoice) =>
    `${owner}/logo/preview/${kind}?${new URLSearchParams(choice)}`,
  applyLogo: (id: string, choice: LogoChoice) => request<Branding>(`/api/brands/${id}/logo`, json("PUT", choice)),
  logoVectorUrl: (id: string, kind: LogoKind) => `/api/brands/${id}/logo/files/${kind}.svg`,
  uploadFont: (id: string, role: FontRole, file: File) =>
    request<Branding>(`/api/brands/${id}/branding/fonts/${role}`, upload(file)),
  deleteFont: (id: string, role: FontRole) => request<Branding>(`/api/brands/${id}/branding/fonts/${role}`, json("DELETE")),
  media: (id: string, kind: MediaKind | "", query: string) =>
    request<MediaLibrary>(`/api/brands/${id}/media?kind=${kind}&q=${encodeURIComponent(query)}`),
  uploadMedia: (id: string, file: File, onProgress: (share: number) => void) =>
    sendWithProgress<MediaAsset>(`/api/brands/${id}/media`, file, onProgress),
  /** Adres zdjęcia u dostawcy służy tylko jako wersja: nowe zdjęcie omija pamięć przeglądarki. */
  avatarUrl: (id: string, kind: "channel" | "candidate" | "partner", account: number, source: string) =>
    `/api/brands/${id}/avatars/${kind}/${account}?v=${encodeURIComponent(source.split("?")[0])}`,
  updateMedia: (id: string, asset: number, data: { description: string; tags: string[] }) =>
    request<MediaAsset>(`/api/brands/${id}/media/${asset}`, json("PATCH", data)),
  deleteMedia: (id: string, asset: number) => request<void>(`/api/brands/${id}/media/${asset}`, json("DELETE")),
  mediaUrl: (id: string, asset: number, download = false) =>
    `/api/brands/${id}/media/${asset}/file${download ? "?download=true" : ""}`,
  mediaThumbUrl: (id: string, asset: number) => `/api/brands/${id}/media/${asset}/thumb`,
  exportUrl: (id: string, withMedia: boolean) => `/api/brands/${id}/export?media=${withMedia}`,
  importBrand: (file: File, onProgress: (share: number) => void) =>
    sendWithProgress<ImportResult>("/api/import", file, onProgress),
  transferPrompt: () => request<{ prompt: string }>("/api/transfer/prompt"),
  previewTransfer: (text: string) => request<TransferPreview>("/api/transfer/preview", json("POST", { text })),
  transfer: (text: string) => request<ImportResult>("/api/transfer", json("POST", { text })),
  skills: (id: string) => request<BrandSkill[]>(`/api/brands/${id}/skills`),
  setSkillInstructions: (id: string, key: string, instructions: string | null) =>
    request<BrandSkill[]>(`/api/brands/${id}/skills/${key}/instructions`, json("PUT", { instructions })),
  addSkill: (id: string, skill: CustomSkillInput) => request<BrandSkill[]>(`/api/brands/${id}/skills`, json("POST", skill)),
  updateSkill: (id: string, key: string, skill: CustomSkillInput) =>
    request<BrandSkill[]>(`/api/brands/${id}/skills/${key}`, json("PUT", skill)),
  deleteSkill: (id: string, key: string) => request<BrandSkill[]>(`/api/brands/${id}/skills/${key}`, json("DELETE")),
  welcome: () => request<Welcome>("/api/welcome"),
  saveProfile: (name: string) => request<{ name: string }>("/api/profile", json("PUT", { name })),
  overview: (id: string, week: string) => request<BrandOverview>(`/api/brands/${id}/overview?week=${week}`),
  streamUrl: (id: string) => `/api/brands/${id}/stream`,
  sterPlan: (id: string, text: string) => request<SterPlan>(`/api/brands/${id}/ster`, json("POST", { text })),
  notifications: (after: number) => request<NotificationFeed>(`/api/notifications?after=${after}`),
  readNotifications: () => request<NotificationFeed>("/api/notifications/read", json("POST")),
  clearNotifications: () => request<NotificationFeed>("/api/notifications", json("DELETE")),
  removeNotification: (id: number) => request<NotificationFeed>(`/api/notifications/${id}`, json("DELETE")),
  refreshSettings: (id: string) => request<RefreshSettings>(`/api/brands/${id}/channels/refresh-settings`),
  saveRefreshSettings: (id: string, data: { days: number[]; time: string }) =>
    request<RefreshSettings>(`/api/brands/${id}/channels/refresh-settings`, json("PUT", data)),
  production: (id: string) => request<ProductionOverview>(`/api/brands/${id}/production`),
  createProject: (id: string, data: ProjectInput) =>
    request<ProductionItem>(`/api/brands/${id}/production`, json("POST", data)),
  editProject: (id: string, item: number, content: Draft) =>
    request<ProductionItem>(`/api/brands/${id}/production/${item}/content`, json("PUT", content)),
  chooseSubjects: (id: string, item: number, assets: number[]) =>
    request<ProductionItem>(`/api/brands/${id}/production/${item}/subjects`, json("PUT", { asset_ids: assets })),
  reviseProject: (id: string, item: number, feedback: string) =>
    request<ProductionItem>(`/api/brands/${id}/production/${item}/revise`, json("POST", { feedback })),
  approveProject: (id: string, item: number) =>
    request<ProductionItem>(`/api/brands/${id}/production/${item}/approve`, json("POST")),
  makeImages: (id: string, item: number) =>
    request<ProductionItem>(`/api/brands/${id}/production/${item}/images`, json("POST")),
  makeImageAgain: (id: string, item: number, image: number, prompt = "") =>
    request<ProductionItem>(`/api/brands/${id}/production/${item}/images/${image}/again`, json("POST", { prompt })),
  makeOwnImage: (id: string, item: number, image: number, prompt: string, quality: ImageQuality) =>
    request<ProductionItem>(`/api/brands/${id}/production/${item}/images/${image}/again`, json("POST", { prompt, quality, own: true })),
  reviewVisually: (id: string, item: number, kind: ReviewKind) =>
    request<ProductionItem>(`/api/brands/${id}/production/${item}/review/${kind}`, json("POST")),
  imageUrl: (id: string, item: number, image: number, version: string) =>
    `/api/brands/${id}/production/${item}/images/${image}?v=${encodeURIComponent(version)}`,
  imagesZipUrl: (id: string, item: number) => `/api/brands/${id}/production/${item}/images.zip`,
  deleteProject: (id: string, item: number) => request<void>(`/api/brands/${id}/production/${item}`, json("DELETE")),
  makeVideo: (id: string, item: number, step = "", prompt = "") =>
    request<ProductionItem>(`/api/brands/${id}/production/${item}/video${step}`, json("POST", { prompt })),
  videoQuote: (id: string, item: number, reset = "", scene?: number) =>
    request<VideoQuote>(`/api/brands/${id}/production/${item}/video/quote?${new URLSearchParams(
      { reset, ...(scene === undefined ? {} : { scene: String(scene) }) })}`),
  useRecording: (id: string, item: number, scene: number, recording: Recording) =>
    request<ProductionItem>(`/api/brands/${id}/production/${item}/video/scenes/${scene}/recording`, json("PUT", recording)),
  dropRecording: (id: string, item: number, scene: number) =>
    request<ProductionItem>(`/api/brands/${id}/production/${item}/video/scenes/${scene}/recording`, json("DELETE")),
  frameUrl: (id: string, item: number, scene: number, version: string) =>
    `/api/brands/${id}/production/${item}/video/scenes/${scene}/frame?v=${encodeURIComponent(version)}`,
  videoUrl: (id: string, item: number, version: string, download = false) =>
    `/api/brands/${id}/production/${item}/video/file?v=${encodeURIComponent(version)}${download ? "&download=true" : ""}`,
  openEdit: (id: string, item: number) => request<OpenedEdit>(editUrl(id, item)),
  saveEdit: (id: string, item: number, edit: VideoEdit) => request<{ captions: EditCaption[] }>(editUrl(id, item), json("PUT", edit)),
  dropEdit: (id: string, item: number) => request<void>(editUrl(id, item), json("DELETE")),
  renderEdit: (id: string, item: number) => request<void>(`${editUrl(id, item)}/render`, json("POST")),
  editPicture: (id: string, item: number, body: string) =>
    requestBlobUrl(`${editUrl(id, item)}/picture`, { method: "POST", body }),
  editSource: (id: string, item: number, source: string) => request<EditSource>(`${editUrl(id, item)}/sources/${source}`),
  editFileUrl: (id: string, item: number, source: string) => `${editUrl(id, item)}/sources/${source}/file`,
  editThumbUrl: (id: string, item: number, source: string) => `${editUrl(id, item)}/sources/${source}/thumb`,
  setVideoQuality: (id: string, quality: VideoQuality) =>
    request<ProductionOverview>(`/api/brands/${id}/production/settings/video-quality`,
      json("PUT", { video_quality: quality })),
  saveLayout: (id: string, style: string) =>
    request<Branding>(`/api/brands/${id}/branding/layout`, json("PUT", { style })),
  layoutPreviewUrl: (id: string, layout: string, version: string) =>
    `/api/brands/${id}/branding/layout-preview/${layout}?v=${encodeURIComponent(version)}`,
  saveTuning: (id: string, tuning: Tuning) =>
    request<Branding>(`/api/brands/${id}/branding/tuning`, json("PUT", tuning)),
  proposeDesign: (id: string) => request<DesignProposal>(`/api/brands/${id}/branding/proposal`, json("POST")),
  saveDesign: (id: string, design: Omit<DesignProposal, "reason" | "model">) =>
    request<Branding>(`/api/brands/${id}/branding/design`, json("PUT", design)),
  saveMotion: (id: string, style: string) =>
    request<Branding>(`/api/brands/${id}/branding/motion`, json("PUT", { style })),
  animateImage: (id: string, item: number, image: number, live = false, newClip = false) =>
    request<ProductionItem>(`/api/brands/${id}/production/${item}/images/${image}/animate`,
      json("POST", { live, new_clip: newClip })),
  animationQuote: (id: string, item: number, image: number) =>
    request<{ usd: number | null }>(`/api/brands/${id}/production/${item}/images/${image}/animate/quote`),
  motionUrl: (id: string, item: number, image: number, version: string, download = false) =>
    `/api/brands/${id}/production/${item}/images/${image}/motion?v=${encodeURIComponent(version)}${download ? "&download=true" : ""}`,
  segments: (id: string) => request<Segment[]>(`/api/brands/${id}/audience`),
  createSegment: (id: string, data: SegmentInput) => request<Segment[]>(`/api/brands/${id}/audience`, json("POST", data)),
  updateSegment: (id: string, segment: number, data: SegmentInput) =>
    request<Segment[]>(`/api/brands/${id}/audience/${segment}`, json("PUT", data)),
  acceptSegment: (id: string, segment: number) =>
    request<Segment[]>(`/api/brands/${id}/audience/${segment}/accept`, json("POST")),
  deleteSegment: (id: string, segment: number) =>
    request<Segment[]>(`/api/brands/${id}/audience/${segment}`, json("DELETE")),
  proposeSegments: (id: string) => request<Segment[]>(`/api/brands/${id}/audience/propose`, json("POST")),
  importSegments: (id: string, file: File) =>
    request<{ added: number; notes: string[]; segments: Segment[] }>(`/api/brands/${id}/audience/import`,
      { ...upload(file), method: "POST" }),
  segmentsCsvUrl: (id: string) => `/api/brands/${id}/audience/export.csv`,
  partners: (id: string) => request<PartnersOverview>(`/api/brands/${id}/audience/partners`),
  savePartner: (id: string, data: PartnerInput, partner?: number) =>
    request<PartnersOverview>(`/api/brands/${id}/audience/partners${partner ? `/${partner}` : ""}`,
      json(partner ? "PUT" : "POST", data)),
  deletePartner: (id: string, partner: number) =>
    request<PartnersOverview>(`/api/brands/${id}/audience/partners/${partner}`, json("DELETE")),
  assessPartner: (id: string, partner: number) =>
    request<PartnersOverview>(`/api/brands/${id}/audience/partners/${partner}/assess`, json("POST")),
  partnersFromCandidates: (id: string, candidateIds: number[]) =>
    request<PartnersOverview>(`/api/brands/${id}/audience/partners/from-candidates`, json("POST", { candidate_ids: candidateIds })),
  importPartners: (id: string, file: File) =>
    request<PartnersOverview & { added: number; notes: string[] }>(`/api/brands/${id}/audience/partners/import`,
      { ...upload(file), method: "POST" }),
  partnersCsvUrl: (id: string) => `/api/brands/${id}/audience/partners/export.csv`,
  publishing: (id: string) => request<PublishingOverview>(`/api/brands/${id}/publishing`),
  schedulePublication: (id: string, data: { item_id: number; platform: string; scheduled_at: string; channel_id: number | null }) =>
    request<PublishingOverview>(`/api/brands/${id}/publishing`, json("POST", data)),
  reschedulePublication: (id: string, publication: number, scheduledAt: string) =>
    request<PublishingOverview>(`/api/brands/${id}/publishing/${publication}`, json("PATCH", { scheduled_at: scheduledAt })),
  markPublished: (id: string, publication: number, postUrl: string) =>
    request<PublishingOverview>(`/api/brands/${id}/publishing/${publication}/published`, json("POST", { post_url: postUrl })),
  deletePublication: (id: string, publication: number) =>
    request<PublishingOverview>(`/api/brands/${id}/publishing/${publication}`, json("DELETE")),
  deliveryPreview: (id: string, publication: number) =>
    request<DeliveryPreview>(`/api/brands/${id}/publishing/${publication}/delivery`),
  deliver: (id: string, publication: number, consent: DeliveryConsent) =>
    request<PublishingOverview>(`/api/brands/${id}/publishing/${publication}/delivery`, json("POST", consent)),
  withdrawDelivery: (id: string, publication: number) =>
    request<PublishingOverview>(`/api/brands/${id}/publishing/${publication}/delivery`, json("DELETE")),
  packageUrl: (id: string, item: number) => `/api/brands/${id}/publishing/package/${item}`,
  publicationResults: (id: string) =>
    request<{ results: PublicationResult[] }>(`/api/brands/${id}/publishing/results`),
  saveMetrics: (id: string, publication: number, metrics: PublicationMetrics) =>
    request<{ results: PublicationResult[] }>(`/api/brands/${id}/publishing/${publication}/metrics`, json("PUT", metrics)),
  proposedInsights: (id: string) => request<{ insights: MemoryEntry[] }>(`/api/brands/${id}/publishing/insights`),
  publicationInsights: (id: string) =>
    request<{ insights: MemoryEntry[]; model: string }>(`/api/brands/${id}/publishing/insights`, json("POST")),
  chooseAlternative: (id: string, item: number) =>
    request<ProductionItem>(`/api/brands/${id}/production/${item}/alternative`, json("POST")),
  recomposeImages: (id: string, item: number) =>
    request<ProductionItem>(`/api/brands/${id}/production/${item}/images/recompose`, json("POST")),
  saveCaptionStyle: (id: string, style: string) =>
    request<Branding>(`/api/brands/${id}/branding/caption-style`, json("PUT", { style })),
  captionPreviewUrl: (id: string, style: string, version: string) =>
    `/api/brands/${id}/branding/caption-preview/${style}?v=${encodeURIComponent(version)}`,
  saveStyleNote: (id: string, note: string) =>
    request<Branding>(`/api/brands/${id}/branding/style-note`, json("PUT", { note })),
  uploadStyleImage: (id: string, file: File) =>
    request<Branding>(`/api/brands/${id}/branding/style-images`, { ...upload(file), method: "POST" }),
  deleteStyleImage: (id: string, name: string) =>
    request<Branding>(`/api/brands/${id}/branding/style-images/${name}`, json("DELETE")),
  styleImageUrl: (id: string, name: string) => `/api/brands/${id}/branding/style-images/${name}`,
  saveVoiceSettings: (id: string, settings: VoiceSettings) =>
    request<Branding>(`/api/brands/${id}/branding/voice-settings`, json("PUT", settings)),
  voicePreview: (id: string, settings: VoiceSettings) =>
    requestBlobUrl(`/api/brands/${id}/branding/voice-preview`, json("POST", settings)),
  voices: (id: string) => request<Voice[]>(`/api/brands/${id}/branding/voices`),
  saveVoice: (id: string, voice: { voice_id: string; voice_name: string }) =>
    request<Branding>(`/api/brands/${id}/branding/voice`, json("PUT", voice)),
  setApproval: (id: string, approval: "manual" | "auto") =>
    request<ProductionOverview>(`/api/brands/${id}/production/settings/approval`, json("PUT", { approval })),
  costs: (month: string) => request<CostSummary>(`/api/costs?month=${month}`),
  prices: () => request<PriceList>("/api/costs/prices"),
  setPrice: (key: string, usd: number | null) =>
    request<PriceList>(`/api/costs/prices/${encodeURIComponent(key)}`, json("PUT", { usd })),
  setBudget: (id: string, monthly_usd: number | null) =>
    request<{ monthly_usd: number | null }>(`/api/brands/${id}/budget`, json("PUT", { monthly_usd })),
  topics: (id: string, status?: TopicStatus) =>
    request<Topic[]>(`/api/brands/${id}/topics${status ? `?status=${status}` : ""}`),
  setTopicStatus: (id: string, topic: number, status: TopicStatus) =>
    request<Topic>(`/api/brands/${id}/topics/${topic}`, json("PATCH", { status })),

  integrations: () => request<IntegrationStatus[]>("/api/integrations"),
  saveKey: (provider: string, secret: string) =>
    request<IntegrationStatus>(`/api/integrations/${provider}`, json("PUT", { secret })),
  checkKey: (provider: string) => request<IntegrationStatus>(`/api/integrations/${provider}/check`, json("POST")),
  disconnect: (provider: string) => request<void>(`/api/integrations/${provider}`, json("DELETE")),
};

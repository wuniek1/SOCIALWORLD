import type { Channel, DataSources } from "./types";

/** Konto spoza listy serwisów (blog, Threads, newsletter): nazwa i link, bez pobierania danych. */
export const OTHER = { key: "other", name: "Inne konto" };

const PROFILE_URL: Record<string, (id: string) => string> = {
  youtube: (id) => `https://www.youtube.com/channel/${id}`,
  instagram: (id) => `https://www.instagram.com/${id}/`,
  tiktok: (id) => `https://www.tiktok.com/@${id}`,
  facebook: (id) => `https://www.facebook.com/${id}`,
  linkedin: (id) => `https://www.linkedin.com/company/${id}/`,
  other: (id) => id,
};

export const profileUrl = (channel: Channel) =>
  channel.platform === "youtube" && !channel.external_id.startsWith("UC")
    ? `https://www.youtube.com/@${channel.external_id}`
    : PROFILE_URL[channel.platform](channel.external_id);

/** Przybliżona cena odświeżenia jednego profilu w Apify (USD). YouTube jest bezpłatny. */
const REFRESH_USD: Record<string, number> = { instagram: 0.003, tiktok: 0.1, facebook: 0.1 };

export const APIFY_COST_HINT =
  "Odświeżenie Instagrama, TikToka i Facebooka jest płatne w Apify: ok. 0,003 USD za profil Instagrama " +
  "i ok. 0,10 USD za profil TikToka lub stronę Facebooka.";

export const canRefresh = (channel: Channel, sources: DataSources) =>
  (channel.platform === "youtube" && sources.youtube) || (channel.platform in REFRESH_USD && sources.apify);

export const refreshCost = (channels: Channel[]) =>
  channels.reduce((sum, channel) => sum + (REFRESH_USD[channel.platform] ?? 0), 0);

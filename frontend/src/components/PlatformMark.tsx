import { OTHER } from "../accounts";
import { nameOf, useCatalog } from "../catalog";

const PLATFORM_MARKS: Record<string, string> = { instagram: "IG", tiktok: "TT", youtube: "YT", facebook: "FB", linkedin: "in", other: "↗" };

/** Kolorowy znaczek serwisu (bez logotypów serwisów). */
export function PlatformMark({ platform }: { platform: string }) {
  const catalog = useCatalog();
  if (!platform) return <span className="platform-mark" aria-hidden>?</span>;
  return (
    <span className={`platform-mark platform-${platform}`} title={nameOf([...catalog.platforms, OTHER], platform)}>
      {PLATFORM_MARKS[platform] ?? platform}
    </span>
  );
}

import { useCatalog } from "../catalog";

/** Lista „Serwis: Wszystkie / YouTube / Instagram…” z liczbą pozycji przy każdym serwisie. */
export function PlatformFilter({ value, onChange, counts }: {
  value: string;
  onChange: (value: string) => void;
  counts: Record<string, number>;
}) {
  const { platforms } = useCatalog();
  const total = Object.values(counts).reduce((sum, count) => sum + count, 0);
  return (
    <label className="field platform-filter">
      <span className="field-label">Serwis</span>
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="all">Wszystkie ({total})</option>
        {platforms.map((platform) => (
          <option key={platform.key} value={platform.key}>{platform.name} ({counts[platform.key] ?? 0})</option>
        ))}
      </select>
    </label>
  );
}

export function countBy<T extends { platform: string }>(items: T[]): Record<string, number> {
  return items.reduce<Record<string, number>>((counts, item) => {
    counts[item.platform] = (counts[item.platform] ?? 0) + 1;
    return counts;
  }, {});
}

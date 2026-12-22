import { useCatalog } from "../catalog";

/** Filtr serwisu: przyciski z liczbą pozycji; serwisy bez pozycji są ukryte. */
export function PlatformFilter({ value, onChange, counts }: {
  value: string;
  onChange: (value: string) => void;
  counts: Record<string, number>;
}) {
  const { platforms } = useCatalog();
  const total = Object.values(counts).reduce((sum, count) => sum + count, 0);
  const options: [string, string, number][] = [
    ["all", "Wszystkie", total],
    ...platforms.filter((p) => counts[p.key]).map((p): [string, string, number] => [p.key, p.name, counts[p.key]]),
  ];
  return (
    <div className="filters" role="group" aria-label="Serwis">
      {options.map(([key, name, count]) => (
        <button key={key} type="button" className={`chip${value === key ? " chip-on" : ""}`} aria-pressed={value === key}
          onClick={() => onChange(key)}>
          {name} <span className="chip-count">{count.toLocaleString("pl-PL")}</span>
        </button>
      ))}
    </div>
  );
}

export function countBy<T extends { platform: string }>(items: T[]): Record<string, number> {
  return items.reduce<Record<string, number>>((counts, item) => {
    counts[item.platform] = (counts[item.platform] ?? 0) + 1;
    return counts;
  }, {});
}

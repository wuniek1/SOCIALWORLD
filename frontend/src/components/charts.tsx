/** Małe wykresy w kolorach marki. Każdy ma obok liczbę albo opis, więc kolor nigdy nie jest jedyną informacją. */

/** Linia zmian, np. liczby obserwujących. */
export function Sparkline({ values, width = 84, height = 24, label }: { values: number[]; width?: number; height?: number; label: string }) {
  if (values.length < 2) return <span className="muted">—</span>;
  const low = Math.min(...values);
  const range = Math.max(...values) - low || 1;
  const pad = 3;
  const points = values.map((value, index) => [
    pad + (index / (values.length - 1)) * (width - 2 * pad),
    height - pad - ((value - low) / range) * (height - 2 * pad),
  ]);
  const [x, y] = points[points.length - 1];
  return (
    <svg className="sparkline" width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label}>
      <title>{label}</title>
      <polyline points={points.map((point) => point.join(",")).join(" ")} />
      <circle cx={x} cy={y} r="3" />
    </svg>
  );
}

/** Pasek od 0 do max z liczbą po lewej (wzór z księgi marki). */
export function Bar({ value, max = 100, text }: { value: number; max?: number; text?: string }) {
  const share = max > 0 ? Math.min(Math.max(value / max, 0), 1) : 0;
  return (
    <span className="bar">
      <span className="bar-value">{text ?? value}</span>
      <span className="bar-track" aria-hidden><span style={{ width: `${share * 100}%` }} /></span>
    </span>
  );
}

/** Wynik 0–100 jako pierścień. */
export function ScoreRing({ score, size = 40 }: { score: number; size?: number }) {
  const stroke = Math.max(4, size / 11);
  const radius = (size - stroke) / 2;
  const length = 2 * Math.PI * radius;
  return (
    <span className="score-ring" style={{ width: size, height: size, fontSize: size * 0.34 }} role="img" aria-label={`Wynik ${score} na 100`}>
      <svg width={size} height={size} aria-hidden>
        <circle cx={size / 2} cy={size / 2} r={radius} strokeWidth={stroke} className="ring-track" />
        <circle cx={size / 2} cy={size / 2} r={radius} strokeWidth={stroke} className="ring-value"
          strokeDasharray={`${(score / 100) * length} ${length}`} transform={`rotate(-90 ${size / 2} ${size / 2})`} />
      </svg>
      <span>{score}</span>
    </span>
  );
}

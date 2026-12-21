import { Link } from "react-router-dom";
import type { WaveState, WaveStep } from "../types";

/** Wysokość grzbietu fali pod każdym z 5 modułów (w pikselach od góry, pole 120 px). */
const CREST = [88, 40, 76, 22, 62];
const X = (index: number) => 100 + index * 200;

const SYMBOL: Record<WaveState, string> = { done: "✓", todo: "", running: "", waiting: "!", error: "!" };
const LABEL: Record<WaveState, string> = {
  done: "Gotowe", todo: "Do zrobienia", running: "W toku", waiting: "Czeka na Ciebie", error: "Błąd",
};

/** Odcinek krzywej Catmulla-Roma między węzłami i oraz i+1, zapisany jako krzywa Béziera. */
function segment(index: number): string {
  const point = (i: number) => [X(Math.max(0, Math.min(4, i))), CREST[Math.max(0, Math.min(4, i))]];
  const [p0, p1, p2, p3] = [point(index - 1), point(index), point(index + 1), point(index + 2)];
  const c1 = [p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6];
  const c2 = [p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6];
  return `M${p1} C${c1} ${c2} ${p2}`;
}

const EDGES = `M0,${CREST[0] + 6} L${X(0)},${CREST[0]} M${X(4)},${CREST[4]} L1000,${CREST[4] - 10}`;

export function Wave({ steps }: { steps: WaveStep[] }) {
  return (
    <section className="wave card" aria-label="Fala tygodnia: stan pięciu modułów">
      <svg className="wave-line" viewBox="0 0 1000 120" preserveAspectRatio="none" aria-hidden>
        <path d={EDGES} />
        {steps.slice(0, -1).map((step, index) => (
          <path key={step.key} d={segment(index)} className={step.state === "done" ? "wave-done" : ""} />
        ))}
      </svg>
      <ol className="wave-steps">
        {steps.map((step, index) => (
          <li key={step.key} style={{ left: `${10 + index * 20}%`, top: CREST[index] }}>
            <Link to={step.link} className={`wave-node wave-${step.state}`}>
              <span className="wave-dot" aria-hidden>{SYMBOL[step.state]}</span>
              <strong>{step.name}</strong>
              <span className="wave-detail">
                <span className="visually-hidden">{LABEL[step.state]}: </span>{step.detail}
              </span>
            </Link>
          </li>
        ))}
      </ol>
    </section>
  );
}

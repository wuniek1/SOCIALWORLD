import type { Topic } from "../types";

const MIN = 26; // średnica w pikselach dla wyniku 0
const MAX = 52; // i dla wyniku 100
// Szacowany rozmiar pola: wystarcza, żeby rozsunąć punkty i wybrać podpisy, które się nie zderzą.
const FIELD = { width: 900, height: 420 };
const LABEL = { width: 164, height: 20 };

type Box = { left: number; right: number; top: number; bottom: number };
type Dot = { topic: Topic; size: number; x: number; y: number; labelled: boolean };

const boxAt = (x: number, y: number, width: number, height: number): Box =>
  ({ left: x - width / 2, right: x + width / 2, top: y + height / 2, bottom: y - height / 2 });
const collide = (a: Box, b: Box) => a.left < b.right && b.left < a.right && a.bottom < b.top && b.bottom < a.top;

/** Miejsca punktów od najlepszego tematu; zasłonięty punkt przesuwa się w bok, a podpis dostaje ten, który ma miejsce. */
function place(topics: Topic[]): Dot[] {
  const dots = [...topics].sort((a, b) => b.score - a.score).reduce<Dot[]>((placed, topic) => {
    const size = MIN + (MAX - MIN) * (topic.score / 100);
    const y = (topic.score_parts.momentum / 100) * FIELD.height;
    let x = (topic.score_parts.fit / 100) * FIELD.width;
    while (x > 0 && placed.some((dot) => Math.hypot(dot.x - x, dot.y - y) < (dot.size + size) / 2)) x -= 6;
    return [...placed, { topic, size, x: Math.max(x, 0), y, labelled: false }];
  }, []);
  const taken = dots.map((dot) => boxAt(dot.x, dot.y, dot.size, dot.size));
  for (const dot of dots) {
    const label = boxAt(dot.x, dot.y - dot.size / 2 - 3 - LABEL.height / 2, LABEL.width, LABEL.height);
    dot.labelled = label.right <= FIELD.width + 40 && !taken.some((box) => collide(box, label));
    if (dot.labelled) taken.push(label);
  }
  return dots;
}

/** Mapa tematów: w prawo rośnie dopasowanie do marki, w górę tempo, a wielkość i liczba to wynik.
 * Tematy z prawego górnego rogu warto robić teraz. */
export function TopicMap({ topics, onOpen }: { topics: Topic[]; onOpen: (id: number) => void }) {
  return (
    <figure className="topic-map">
      <div className="topic-map-field">
        <span className="topic-map-best">Rób teraz</span>
        <span className="topic-map-corner">Pasuje, ale rośnie wolniej</span>
        {place(topics).map(({ topic, size, x, y, labelled }) => (
          <button key={topic.id} type="button" className="topic-dot" onClick={() => onOpen(topic.id)}
            aria-label={`${topic.title}: wynik ${topic.score}, dopasowanie ${topic.score_parts.fit}, tempo ${topic.score_parts.momentum}`}
            style={{ left: `${(x / FIELD.width) * 100}%`, bottom: `${(y / FIELD.height) * 100}%`, width: size, height: size }}>
            {topic.score}
            {labelled && <span className="topic-dot-label" aria-hidden>{topic.title}</span>}
            <span className="topic-dot-name" aria-hidden>{topic.title}</span>
          </button>
        ))}
      </div>
      <figcaption><span>Dopasowanie do marki →</span></figcaption>
      <span className="topic-map-y">Tempo →</span>
    </figure>
  );
}

import { Link } from "react-router-dom";
import type { ProductionItem, WaveState } from "../types";

type Step = { who: string; task: string; state: WaveState; detail: string; target?: string; link?: string };

const SYMBOL: Record<WaveState, string> = { done: "✓", running: "◐", waiting: "●", error: "!", todo: "○" };
const SPOKEN: Record<WaveState, string> = {
  done: "gotowe", running: "w toku", waiting: "czeka na Ciebie", error: "błąd", todo: "później",
};

function mediaStep(item: ProductionItem, video: boolean): Step {
  if (video) {
    const clip = item.video;
    const base = { who: "Reżyser i lektor", task: "Kadry, klipy, lektor, muzyka i montaż", target: "wideo" };
    if (!clip) return { ...base, state: "todo", detail: "Wyceń i zleć wideo po akceptacji szkicu" };
    if (clip.status === "generating") return { ...base, state: "running", detail: clip.stage || "Wideo w toku" };
    if (clip.status === "failed") return { ...base, state: "error", detail: clip.error };
    return { ...base, state: "done", detail: `Rolka gotowa · ${Math.round(clip.duration)} s` };
  }
  const images = item.images;
  const base = { who: "Grafik", task: "Grafiki w stylu marki", target: "grafiki" };
  if (images.length === 0) return { ...base, state: "todo", detail: "Zleć grafiki po akceptacji szkicu" };
  const ready = images.filter((image) => image.status === "done").length;
  if (images.some((image) => image.status === "generating")) return { ...base, state: "running", detail: `${ready} z ${images.length}` };
  if (images.some((image) => image.status === "failed")) return { ...base, state: "error", detail: `Gotowe ${ready} z ${images.length}` };
  return { ...base, state: "done", detail: `${ready} gotowe` };
}

function stepsOf(item: ProductionItem, brandId: string, author: string, video: boolean): Step[] {
  const writing = item.status === "generating";
  const ready = item.status === "to_approve" || item.status === "approved";
  const review = item.review;
  const media = mediaStep(item, video);
  const visual = item.reviews[video ? "video" : "graphics"];
  return [
    {
      who: author, task: "Szkic: hak, scenariusz albo slajdy, opis i CTA",
      state: writing ? "running" : item.status === "failed" ? "error" : "done",
      detail: writing ? "Pisze szkic" : item.status === "failed" ? item.error : item.author_model || "Szkic gotowy",
    },
    {
      who: review.checks?.map((check) => check.name).join(", ") || "Strażnik marki i Kontrola jakości", task: "Zgodność z marką, fakty, wymogi formatu", target: "kontrola",
      state: review.score === undefined ? (writing ? "running" : "todo") : "done",
      detail: review.score === undefined ? "Sprawdzą szkic, gdy będzie gotowy"
        : `${review.score}/100 · ${review.passed ? "bez uwag" : "są uwagi"}`,
    },
    {
      who: "Ty", task: "Akceptacja szkicu", target: "akceptacja",
      state: item.status === "approved" ? "done" : item.status === "to_approve" ? "waiting" : "todo",
      detail: item.status === "approved" ? (item.auto_approved ? "Zatwierdzony automatycznie" : "Zatwierdzony")
        : item.status === "to_approve" ? "Zatwierdź albo poproś o poprawkę" : "Po szkicu i kontroli",
    },
    ready ? media : { ...media, state: "todo" },
    {
      who: "Ocena wizualna (GPT)", task: "Ocena gotowych obrazów i poprawki", target: media.target,
      state: !visual ? "todo" : visual.status === "generating" ? "running" : visual.status === "failed" ? "error" : "done",
      detail: !visual ? "Po grafikach albo rolce"
        : visual.status === "done" ? `${visual.score}/100${visual.outdated ? " · nieaktualna" : ""}` : visual.error || "Ocenia",
    },
    {
      who: "High Tide", task: "Publikacja i wyniki",
      state: item.status === "approved" && media.state === "done" ? "waiting" : "todo",
      detail: item.status === "approved" && media.state === "done" ? "Zaplanuj publikację" : "Po akceptacji i materiałach",
      link: `/marka/${brandId}/publikacja`,
    },
  ];
}

/** Plan Załogi obok projektu: kto nad czym pracuje, co jest gotowe i co czeka na Ciebie. */
export function CrewPlan({ item, brandId, author, video }: { item: ProductionItem; brandId: string; author: string; video: boolean }) {
  const steps = stepsOf(item, brandId, author, video);
  const next = steps.find((step) => step.state === "waiting" || step.state === "error");
  return (
    <aside className="crew-plan" aria-labelledby="crew-title">
      <h2 id="crew-title">Plan Załogi</h2>
      <ol>
        {steps.map((step) => (
          <li key={step.who + step.task} className={`crew-${step.state}`}>
            <span className="crew-mark" aria-hidden>{SYMBOL[step.state]}</span>
            <span className="crew-text">
              <strong>{step.who}</strong>
              <span>{step.task}</span>
              <span className="crew-detail"><span className="visually-hidden">{SPOKEN[step.state]}: </span>{step.detail}</span>
            </span>
          </li>
        ))}
      </ol>
      {next && (next.link
        ? <Link to={next.link} className="button button-primary">{next.detail} →</Link>
        : <a href={`#${next.target}`} className="button button-primary">{next.detail} ↓</a>)}
    </aside>
  );
}

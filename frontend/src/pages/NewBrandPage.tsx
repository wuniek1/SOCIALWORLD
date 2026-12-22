import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { useCatalog } from "../catalog";
import { Icon, type IconName } from "../components/Icon";
import { ConfirmButton, ErrorNotice, PageHeader } from "../components/ui";
import { formatDateTime } from "../format";
import { useLoad } from "../useLoad";

/** Trzy drogi do nowej marki: z pomocą kreatora, samodzielnie albo z innego miejsca. */
export function NewBrandPage() {
  const { first_wave: wave } = useCatalog();
  const { data: drafts, error, reload } = useLoad(async () => {
    const [waves, guides] = await Promise.all([api.brandDrafts(), api.guides()]);
    return [...waves.map((entry) => ({ ...entry, to: `kreator/${entry.id}`, discard: api.discardDraft })),
      ...guides.map((entry) => ({ ...entry, to: `materialy/${entry.id}`, discard: api.discardGuide }))];
  }, []);
  const [problem, setProblem] = useState("");
  const ways: { to: string; icon: IconName; title: string; text: string; go: string; first?: boolean }[] = [
    { to: "kreator", icon: "flow", title: wave.name, first: true, go: "Stwórz z DËNËGA",
      text: "Masz pomysł, ale nie masz marki. Podpowiemy nazwę, opis, głos, kolory, fonty i Załogę. Ty wybierasz." },
    { to: "wlasna", icon: "studio", title: "Mam już markę", go: "Wpisz sam", text: "Znasz nazwę, opis i kolory. Wpiszesz je w kilku krokach, bez kosztów." },
    { to: "/przenies", icon: "download", title: "Przenoszę markę", go: "Zaimportuj", text: "Z brand guide'u, logo i fontów (ZIP, PDF), z ChatGPT, Claude albo z kopii innego Studia." },
  ];

  async function discard(action: Promise<void>) {
    try {
      await action;
      setProblem("");
      await reload();
    } catch (e) {
      setProblem((e as Error).message);
    }
  }

  return (
    <>
      <PageHeader title="Nowa marka" lead={`${wave.motto}. Od czego zaczynasz?`} />
      <div className="ways">
        {ways.map((way) => (
          <Link key={way.to} to={way.to} className={`way${way.first ? " way-first" : ""}`}>
            <Icon name={way.icon} size={26} />
            <strong>{way.title}</strong>
            <span>{way.text}</span>
            <span className="way-go">{way.go} →</span>
          </Link>
        ))}
      </div>
      {(error || problem) && <ErrorNotice message={error || problem} />}
      {drafts && drafts.length > 0 && (
        <section>
          <h2 className="section-title">Rozpoczęte marki</h2>
          <ul className="row-list">
            {drafts.map((draft) => (
              <li key={draft.id}>
                <span className="row-main">
                  <Link to={draft.to} className="clamp-1">{draft.title}</Link>
                  <span className="muted small">{draft.status === "working" ? "Załoga pracuje" : formatDateTime(draft.updated_at)}</span>
                </span>
                {draft.status !== "working" && (
                  <ConfirmButton label="Porzuć" question="Porzucić tę markę?" confirm="Tak, porzuć" onConfirm={() => discard(draft.discard(draft.id))} />
                )}
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}

import { useEffect, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api";
import { nameOf, useCatalog } from "../catalog";
import { formatDateTime } from "../format";
import { useLoad } from "../useLoad";
import type {
  Brand, Draft, ImageQuality, ProductionItem, ProductionOverview, ProjectInput, ProductionImage, ReviewCheck, ReviewKind, Topic, VideoQuality, VideoQuote,
} from "../types";
import { ScoreRing } from "./charts";
import { CrewPlan } from "./CrewPlan";
import { Icon } from "./Icon";
import { useOnNotification } from "./Notifications";
import { OwnRecordings } from "./OwnRecordings";
import { PlatformMark } from "./PlatformMark";
import { SubjectPhotos } from "./SubjectPhotos";
import { Badge, Button, ConfirmButton, Drawer, ErrorNotice, Field, Hint, Loading, Popover } from "./ui";

const STATUS: Record<ProductionItem["status"], { label: string; tone: "neutral" | "ok" | "warn" | "error" }> = {
  generating: { label: "Agenci piszą…", tone: "neutral" },
  to_approve: { label: "Do akceptacji", tone: "warn" },
  approved: { label: "Zatwierdzony", tone: "ok" },
  failed: { label: "Nie powstał", tone: "error" },
};
type Filter = "all" | ProductionItem["status"];
const FILTERS: [Filter, string][] = [
  ["all", "Wszystkie"], ["to_approve", "Do akceptacji"], ["generating", "W toku"], ["approved", "Zatwierdzone"], ["failed", "Nieudane"],
];
const isVideo = (format: string) => format === "short_video" || format === "long_video";

export function ProjectsPanel({ brand, onBrandChange }: { brand: Brand; onBrandChange: () => Promise<void> }) {
  const { data, setData, error, reload } = useLoad(() => api.production(brand.id), [brand.id]);
  const [params, setParams] = useSearchParams();
  const [actionError, setActionError] = useState("");
  const [started, setStarted] = useState("");
  const [filter, setFilter] = useState<Filter>("all");
  const working = data?.items.some((item) =>
    item.status === "generating" || item.video?.status === "generating"
    || item.images.some((image) => image.motion_status === "generating")
    || Object.values(item.reviews).some((review) => review?.status === "generating")
    || item.images.some((image) => image.status === "generating")) ?? false;

  useOnNotification("production", brand.id, reload);
  useEffect(() => {
    if (!working) return;
    const timer = window.setInterval(reload, 4000);
    return () => window.clearInterval(timer);
  }, [working, reload]);

  if (error) return <ErrorNotice message={error} />;
  if (!data) return <Loading />;

  const open = (id: number | null) =>
    setParams(id === null ? { widok: "projekty" } : { widok: "projekty", projekt: String(id) });
  const selected = data.items.find((item) => String(item.id) === params.get("projekt"));

  async function act(action: () => Promise<unknown>) {
    setActionError("");
    try {
      await action();
      await reload();
    } catch (e) {
      setActionError((e as Error).message);
    }
  }

  async function create(input: ProjectInput) {
    setActionError("");
    try {
      await api.createProject(brand.id, input);
      setStarted(input.title);
      await reload();
    } catch (e) {
      setActionError((e as Error).message);
    }
  }

  const shown = data.items.filter((item) => filter === "all" || item.status === filter);

  if (selected) {
    return (
      <>
        {actionError && <ErrorNotice message={actionError} />}
        <ProjectView brandId={brand.id} item={selected} onBack={() => open(null)} act={act} onApproved={onBrandChange}
          onDeleted={async () => { open(null); await reload(); }} quality={data.video_quality}
          onQuality={(quality) => act(async () => setData(await api.setVideoQuality(brand.id, quality)))} />
      </>
    );
  }

  return (
    <>
      <div className="toolbar">
        <div className="filters" role="group" aria-label="Stan projektu">
          {FILTERS.map(([key, name]) => {
            const count = key === "all" ? data.items.length : data.items.filter((item) => item.status === key).length;
            return (key === "all" || count > 0) && (
              <button key={key} type="button" className={`chip${filter === key ? " chip-on" : ""}`} aria-pressed={filter === key}
                onClick={() => setFilter(key)}>{name} <span className="chip-count">{count}</span></button>
            );
          })}
        </div>
        <span className="toolbar-end">
          <ApprovalSettings brandId={brand.id} data={data} onChange={setData} />
          <NewProject brand={brand} onCreate={create} />
        </span>
      </div>
      {actionError && <ErrorNotice message={actionError} />}
      {started && working && (
        <p className="notice notice-info" role="status">
          Agenci piszą szkic „{started}”. Możesz od razu zlecić kolejne, a o gotowych dostaniesz powiadomienie.
        </p>
      )}
      {data.waiting_topics.length > 0 && (
        <section className="waiting">
          <h2>Tematy do napisania <span className="tab-count">{data.waiting_topics.length}</span></h2>
          <ul className="row-list">
            {data.waiting_topics.map((topic) => <WaitingTopic key={topic.id} brand={brand} topic={topic} onCreate={create} />)}
          </ul>
        </section>
      )}
      {shown.length === 0 ? <p className="empty">Nie ma tu jeszcze projektów. Wybierz temat w Amber Finder albo dodaj własny.</p> : (
        <ul className="project-grid">
          {shown.map((item) => <ProjectCard key={item.id} brandId={brand.id} item={item} onOpen={() => open(item.id)} />)}
        </ul>
      )}
    </>
  );
}

function ApprovalSettings({ brandId, data, onChange }: {
  brandId: string; data: ProductionOverview; onChange: (data: ProductionOverview) => void;
}) {
  const [error, setError] = useState("");
  const { approved, without_changes: clean } = data.stats;
  const ready = approved >= 10 && clean / approved >= 0.8;

  async function set(approval: "manual" | "auto") {
    setError("");
    try {
      onChange(await api.setApproval(brandId, approval));
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <Popover align="right" label={<><Icon name="check" size={15} /> Akceptacja: {data.approval === "auto" ? "automatyczna" : "ręczna"} <Icon name="down" size={14} /></>}>
      <label className="field">
        <span className="field-label">Akceptacja materiałów</span>
        <select value={data.approval} onChange={(e) => set(e.target.value as "manual" | "auto")}>
          <option value="manual">Zatwierdzam każdy materiał</option>
          <option value="auto">Automatycznie, gdy nie ma uwag</option>
        </select>
      </label>
      <p className="muted small">
        {approved === 0 ? "Nie zatwierdzono jeszcze żadnego materiału."
          : `${clean} z ostatnich ${approved} zatwierdzonych materiałów przeszło bez Twoich poprawek.`}
        {data.approval === "manual" && ready && " Agenci piszą już w stylu marki: możesz spróbować akceptacji automatycznej."}
      </p>
      <p className="muted small">Automat zatwierdza tylko materiały, do których nikt z kontroli nie ma uwag. Pozostałe czekają na Ciebie.</p>
      {error && <ErrorNotice message={error} />}
    </Popover>
  );
}

function FormatPlatform({ brand, format, platform, onFormat, onPlatform }: {
  brand: Brand; format: string; platform: string; onFormat: (v: string) => void; onPlatform: (v: string) => void;
}) {
  const catalog = useCatalog();
  return (
    <>
      <label className="field">
        <span className="field-label">Format</span>
        <select value={format} onChange={(e) => onFormat(e.target.value)}>
          {brand.formats.map((key) => <option key={key} value={key}>{nameOf(catalog.formats, key)}</option>)}
        </select>
      </label>
      <label className="field">
        <span className="field-label">Serwis</span>
        <select value={platform} onChange={(e) => onPlatform(e.target.value)}>
          {brand.platforms.map((key) => <option key={key} value={key}>{nameOf(catalog.platforms, key)}</option>)}
        </select>
      </label>
    </>
  );
}

/** Dla kogo: segment odbiorców marki (z zakładki Odbiorcy); bez wyboru agent pisze do całej grupy marki. */
function SegmentSelect({ brandId, value, onChange }: { brandId: string; value: number | null; onChange: (id: number | null) => void }) {
  const { data } = useLoad(() => api.segments(brandId), [brandId]);
  const active = (data ?? []).filter((segment) => segment.status === "active");
  if (active.length === 0) return null;
  return (
    <label className="field">
      <span className="field-label">Dla kogo</span>
      <select value={value ?? ""} onChange={(e) => onChange(e.target.value ? Number(e.target.value) : null)}>
        <option value="">Cała grupa docelowa</option>
        {active.map((segment) => <option key={segment.id} value={segment.id}>{segment.name}</option>)}
      </select>
    </label>
  );
}

/** Kto pisze szkic. Widać dopiero, gdy marka ma w Załodze własnego autora. */
function AuthorSelect({ brandId, value, onChange }: { brandId: string; value: string; onChange: (key: string) => void }) {
  const { data } = useLoad(() => api.team(brandId), [brandId]);
  const own = (data ?? []).filter((member) => member.task === "author" && member.enabled);
  if (own.length === 0) return null;
  return (
    <label className="field">
      <span className="field-label">Kto pisze</span>
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">Automatycznie: Scenarzysta albo Copywriter</option>
        {own.map((member) => <option key={member.agent_key} value={member.agent_key}>{member.name}</option>)}
      </select>
    </label>
  );
}

function WaitingTopic({ brand, topic, onCreate }: { brand: Brand; topic: Topic; onCreate: (input: ProjectInput) => Promise<void> }) {
  const [format, setFormat] = useState(brand.formats[0]);
  const [platform, setPlatform] = useState(brand.platforms[0]);
  const [segment, setSegment] = useState<number | null>(null);
  const [author, setAuthor] = useState("");
  const [busy, setBusy] = useState(false);
  const brief = [topic.summary, topic.why_now && `Dlaczego teraz: ${topic.why_now}`, topic.idea?.hook && `Pomysł: ${topic.idea.hook}`]
    .filter(Boolean).join("\n");

  return (
    <li>
      <ScoreRing score={topic.score} size={34} />
      <div className="row-main">
        <strong className="clamp-2" title={topic.title}>{topic.title}</strong>
        <span className="muted small clamp-1">{topic.idea?.hook ? `„${topic.idea.hook}”` : topic.summary}</span>
      </div>
      <Popover align="right" className="button button-secondary" label="Napisz szkic">
        <FormatPlatform brand={brand} format={format} platform={platform} onFormat={setFormat} onPlatform={setPlatform} />
        <SegmentSelect brandId={brand.id} value={segment} onChange={setSegment} />
        <AuthorSelect brandId={brand.id} value={author} onChange={setAuthor} />
        <Button disabled={busy} onClick={async () => {
          setBusy(true);
          await onCreate({ title: topic.title, brief, format, platform, topic_id: topic.id, segment_id: segment, author });
          setBusy(false);
        }}>{busy ? "Zlecam…" : "Zleć szkic"}</Button>
      </Popover>
    </li>
  );
}

function NewProject({ brand, onCreate }: { brand: Brand; onCreate: (input: ProjectInput) => Promise<void> }) {
  const [open, setOpen] = useState(false);
  const [value, setValue] = useState<ProjectInput>({ title: "", brief: "", format: brand.formats[0],
    platform: brand.platforms[0], segment_id: null });
  const [error, setError] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (value.title.trim().length < 3) return setError("Wpisz temat materiału.");
    await onCreate(value);
    setOpen(false);
    setValue({ ...value, title: "", brief: "" });
  }

  return (
    <>
      <Button onClick={() => setOpen(true)}><Icon name="plus" size={16} /> Nowy projekt</Button>
      {open && (
        <Drawer label="Nowy projekt" title="Nowy projekt" onClose={() => setOpen(false)}>
          <form onSubmit={submit}>
            <Field label="Temat" value={value.title} onChange={(title) => setValue({ ...value, title })} maxLength={200}
              placeholder="np. Jak zaparzyć espresso w domu" autoFocus />
            <Field label="Brief" multiline value={value.brief} onChange={(brief) => setValue({ ...value, brief })} maxLength={2000}
              hint="Co ma się znaleźć w materiale, dla kogo, jaki cel. Możesz wskazać nagrania z Materiałów." />
            <FormatPlatform brand={brand} format={value.format} platform={value.platform}
              onFormat={(format) => setValue({ ...value, format })} onPlatform={(platform) => setValue({ ...value, platform })} />
            <SegmentSelect brandId={brand.id} value={value.segment_id ?? null} onChange={(segment_id) => setValue({ ...value, segment_id })} />
            <AuthorSelect brandId={brand.id} value={value.author ?? ""} onChange={(author) => setValue({ ...value, author })} />
            {error && <ErrorNotice message={error} />}
            <Button type="submit">Napisz szkic</Button>
          </form>
        </Drawer>
      )}
    </>
  );
}

/** Karta projektu: miniatura pierwszej grafiki albo hak, a pod spodem stan i ocena. */
function ProjectCard({ brandId, item, onOpen }: { brandId: string; item: ProductionItem; onOpen: () => void }) {
  const catalog = useCatalog();
  const status = STATUS[item.status];
  const cover = item.images.find((image) => image.status === "done");
  const frame = item.video?.scenes.find((scene) => scene.frame);
  return (
    <li>
      <button type="button" className="tile project-card" onClick={onOpen}>
        <span className="project-cover">
          {cover ? <img src={api.imageUrl(brandId, item.id, cover.id, cover.updated_at)} alt="" loading="lazy" />
            : frame && item.video ? <img src={api.frameUrl(brandId, item.id, frame.index, item.video.updated_at)} alt="" loading="lazy" />
              : <span className="clamp-4">{item.content.hook || item.error || (item.status === "generating" ? "Agenci piszą szkic…" : item.title)}</span>}
          <PlatformMark platform={item.platform} />
        </span>
        <strong className="clamp-2">{item.title}</strong>
        <span className="muted small">{nameOf(catalog.formats, item.format)} · {formatDateTime(item.updated_at)}</span>
        <span className="project-foot">
          <Badge tone={status.tone}>{item.auto_approved ? "Zatwierdzony automatycznie" : status.label}</Badge>
          {item.review.score !== undefined && item.status !== "generating" && <ScoreRing score={item.review.score} size={32} />}
        </span>
      </button>
    </li>
  );
}

type ViewProps = {
  brandId: string;
  item: ProductionItem;
  onBack: () => void;
  onApproved: () => Promise<void>;
  act: (action: () => Promise<unknown>) => Promise<void>;
  onDeleted: () => Promise<void>;
  quality: VideoQuality;
  onQuality: (quality: VideoQuality) => void;
};

function ProjectView({ brandId, item, onBack, act, onApproved, onDeleted, quality, onQuality }: ViewProps) {
  const catalog = useCatalog();
  const [editing, setEditing] = useState(false);
  const [feedback, setFeedback] = useState("");
  const [copied, setCopied] = useState(false);
  const status = STATUS[item.status];
  const content = item.content;
  const ready = item.status === "to_approve" || item.status === "approved";

  async function copyCaption() {
    const text = [content.caption, content.cta, content.hashtags.join(" ")].filter(Boolean).join("\n\n");
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div className="project-layout">
      <article>
        <Button variant="quiet" onClick={onBack}>← Wszystkie projekty</Button>
        <header className="project-head">
          <div>
            <h2>{item.title}</h2>
            <p className="muted">
              {nameOf(catalog.formats, item.format)} · {nameOf(catalog.platforms, item.platform)}
              {item.author && ` · pisze: ${item.author_name}`}
              {item.author_model && ` (${item.author_model})`}
              {item.edited && " · poprawiony przez Ciebie"}
            </p>
          </div>
          <Badge tone={status.tone}>{item.auto_approved ? "Zatwierdzony automatycznie" : status.label}</Badge>
        </header>

        {item.status === "generating" && (
          <p className="notice notice-info">Agenci piszą i sprawdzają materiał. Dostaniesz powiadomienie, gdy szkic będzie gotowy.</p>
        )}
        {item.status === "failed" && <ErrorNotice message={item.error} />}

        {ready && item.direction.idea && (
          <details className="fold">
            <summary>Pomysł</summary>
            <p>{item.direction.idea}</p>
            <p className="muted">{item.direction.form}</p>
          </details>
        )}
        {ready && item.review.score !== undefined && <Checks review={item.review} />}
        {ready && !editing && item.alternative?.content && (
          <Alternative draft={item.alternative.content} review={item.alternative.review}
            onChoose={() => act(() => api.chooseAlternative(brandId, item.id))} />
        )}

        {ready && (editing ? (
          <DraftEditor draft={content} video={isVideo(item.format)} onCancel={() => setEditing(false)}
            onSave={(draft) => act(async () => { await api.editProject(brandId, item.id, draft); setEditing(false); })} />
        ) : <DraftView brandId={brandId} draft={content} video={isVideo(item.format)} />)}

        {ready && !editing && (
          <SubjectPhotos brandId={brandId} chosen={item.subjects}
            onChoose={(assets) => act(() => api.chooseSubjects(brandId, item.id, assets))} />
        )}
        {ready && !editing && (isVideo(item.format)
          ? <Video brandId={brandId} item={item} act={act} quality={quality} onQuality={onQuality} />
          : <Graphics brandId={brandId} item={item} act={act} />)}

        {item.feedback.length > 0 && (
          <details className="fold">
            <summary>Twoje uwagi ({item.feedback.length})</summary>
            <ol>{item.feedback.map((note, index) => <li key={index}>{note}</li>)}</ol>
          </details>
        )}

        {item.status !== "generating" && (
          <section id="akceptacja" className="card project-actions">
            {item.status === "to_approve" && !editing && (
              <div className="row">
                <Button onClick={() => act(async () => { await api.approveProject(brandId, item.id); await onApproved(); })}>
                  Zatwierdź
                </Button>
                <Button variant="secondary" onClick={() => setEditing(true)}>Popraw tekst sam</Button>
              </div>
            )}
            {ready && !editing && (
              <div className="row">
                <Button variant="secondary" onClick={copyCaption}>{copied ? "Skopiowano ✓" : "Kopiuj opis, CTA i hashtagi"}</Button>
              </div>
            )}
            {!editing && (
              <form className="revise" onSubmit={(e) => {
                e.preventDefault();
                if (feedback.trim().length >= 3) act(async () => { await api.reviseProject(brandId, item.id, feedback); setFeedback(""); });
              }}>
                <Field label={item.status === "failed" ? "Spróbuj ponownie z uwagą" : "Poproś agentów o poprawkę"} multiline
                  value={feedback} onChange={setFeedback} maxLength={1000}
                  placeholder="np. Mniej żargonu, więcej humoru. Hak ma być pytaniem." />
                <Button type="submit" variant="secondary" disabled={feedback.trim().length < 3}>Wyślij uwagę</Button>
              </form>
            )}
            <ConfirmButton label="Usuń projekt" question="Usunąć projekt?"
              onConfirm={() => act(async () => { await api.deleteProject(brandId, item.id); await onDeleted(); })} />
          </section>
        )}
      </article>
      <CrewPlan item={item} brandId={brandId} video={isVideo(item.format)} author={item.author_name} />
    </div>
  );
}

const IMAGE_COST = "0,05";

function imagesNeeded(item: ProductionItem): number {
  if (item.format !== "graphics") return 1;
  return Math.min(Math.max(item.content.slides.length, 1), 10);
}

function Graphics({ brandId, item, act }: { brandId: string; item: ProductionItem; act: ViewProps["act"] }) {
  const needed = imagesNeeded(item);
  const done = item.images.filter((image) => image.status === "done").length;
  const busy = item.images.some((image) => image.status === "generating");
  const missing = needed - done;
  const [own, setOwn] = useState<ProductionImage | null>(null);

  return (
    <section id="grafiki" className="card graphics">
      <div className="section-head">
        <div className="title-row">
          <h3>Grafiki</h3>
          <Hint>
            <p>
              Grafik opisze obrazy, OpenAI je wygeneruje (bez napisów), a Studio nałoży tekst, kolory i logo marki.
              Ok. {IMAGE_COST} USD za obraz. Poprawki tekstu przenoszą się na grafiki bez nowych kosztów.
            </p>
          </Hint>
        </div>
        <div className="row">
          {done > 0 && <a className="button button-secondary" href={api.imagesZipUrl(brandId, item.id)}>Pobierz wszystkie (ZIP)</a>}
          {done > 0 && !busy && (
            <Button variant="quiet" onClick={() => act(() => api.recomposeImages(brandId, item.id))}>
              Zastosuj układ marki
            </Button>
          )}
          {missing > 0 && !busy && (
            <Button onClick={() => act(() => api.makeImages(brandId, item.id))}>
              {done === 0 ? `Przygotuj grafiki (${needed})` : `Przygotuj brakujące (${missing})`}
            </Button>
          )}
        </div>
      </div>
      {busy && <p className="notice notice-info">Grafiki powstają. Dostaniesz powiadomienie, gdy będą gotowe.</p>}
      {item.images.length > 0 && (
        <ul className="gallery">
          {item.images.map((image) => (
            <li key={image.id}>
              {image.status === "done" && (
                <a href={api.imageUrl(brandId, item.id, image.id, image.updated_at)} target="_blank" rel="noreferrer">
                  <img src={api.imageUrl(brandId, item.id, image.id, image.updated_at)} alt={`Grafika ${image.index + 1}`} />
                </a>
              )}
              {image.status === "generating" && <div className="gallery-wait">Powstaje…</div>}
              {image.status === "failed" && <div className="gallery-wait status-error">{image.error}</div>}
              <div className="row">
                <strong>{image.index + 1}</strong>
                {image.status === "done" && (
                  <a className="button button-quiet" href={api.imageUrl(brandId, item.id, image.id, image.updated_at)} download>
                    Pobierz
                  </a>
                )}
                {image.status !== "generating" && !busy && (
                  <>
                    <Button variant="quiet" onClick={() => act(() => api.makeImageAgain(brandId, item.id, image.id))}>
                      {image.status === "failed" ? "Spróbuj ponownie" : "Nowy obraz"}
                    </Button>
                    <Button variant="quiet" onClick={() => setOwn(image)}>Opis obrazu</Button>
                  </>
                )}
              </div>
              {image.status === "done" && !busy && <Animation brandId={brandId} item={item} image={image} act={act} />}
            </li>
          ))}
        </ul>
      )}
      {own && (
        <OwnImage prompt={own.prompt} onClose={() => setOwn(null)} onOrder={(prompt, quality) => {
          setOwn(null);
          act(() => api.makeOwnImage(brandId, item.id, own.id, prompt, quality));
        }} />
      )}
      {done > 0 && !busy && (
        <VisualReviewPanel brandId={brandId} item={item} kind="graphics" act={act} onFix={(target, prompt) => {
          const image = item.images.find((candidate) => candidate.index === target - 1);
          if (image) act(() => api.makeImageAgain(brandId, item.id, image.id, prompt));
        }} />
      )}
    </section>
  );
}

const IMAGE_QUALITY: Record<ImageQuality, string> = { medium: `Średnia (ok. ${IMAGE_COST} USD)`, high: "Wysoka (ok. 0,20 USD)" };

/** Opis, z którego powstał obraz. Można go poprawić albo zastąpić własnym: Studio go nie przepisuje. */
function OwnImage({ prompt, onClose, onOrder }: {
  prompt: string; onClose: () => void; onOrder: (prompt: string, quality: ImageQuality) => void;
}) {
  const [text, setText] = useState(prompt);
  const [quality, setQuality] = useState<ImageQuality>("medium");
  return (
    <Drawer title="Opis obrazu" label="Opis obrazu" onClose={onClose} wide footer={(
      <Button disabled={text.trim().length < 3} onClick={() => onOrder(text, quality)}>Zrób obraz z tego opisu</Button>
    )}>
      <p className="muted">Popraw opis albo wklej własny. Trafi do generatora słowo w słowo. Studio doda tylko kadrowanie, zasady
        (bez napisów, naturalni ludzie) i rolę dołączonych zdjęć. Nowy obraz zastąpi obecny, więc najpierw pobierz ten, który chcesz zachować.</p>
      <Field label="Opis" multiline value={text} onChange={setText} maxLength={4000} />
      <label className="field">
        <span className="field-label">Jakość</span>
        <select value={quality} onChange={(e) => setQuality(e.target.value as ImageQuality)}>
          {(Object.keys(IMAGE_QUALITY) as ImageQuality[]).map((key) => <option key={key} value={key}>{IMAGE_QUALITY[key]}</option>)}
        </select>
      </label>
    </Drawer>
  );
}

const usd = (value: number) => value.toFixed(2).replace(".", ",");

function Animation({ brandId, item, image, act }: {
  brandId: string; item: ProductionItem; image: ProductionImage; act: ViewProps["act"];
}) {
  const [price, setPrice] = useState<{ usd: number | null } | null>(null);
  const [error, setError] = useState("");
  const running = image.motion_status === "generating";
  const animate = (live: boolean, newClip = false) => {
    setPrice(null);
    act(() => api.animateImage(brandId, item.id, image.id, live, newClip));
  };

  async function quote() {
    setError("");
    try {
      setPrice(await api.animationQuote(brandId, item.id, image.id));
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <div className="animation">
      {running && <p className="muted">Animacja powstaje…</p>}
      {image.motion_status === "failed" && <p className="status-error">{image.motion_error}</p>}
      {image.motion && !running && (
        <>
          <video controls loop muted playsInline preload="metadata"
            src={api.motionUrl(brandId, item.id, image.id, image.updated_at)} />
          <a className="button button-quiet" href={api.motionUrl(brandId, item.id, image.id, image.updated_at, true)}>
            Pobierz animację (MP4)
          </a>
        </>
      )}
      {!running && !price && (
        <div className="row">
          <Button variant="quiet" onClick={() => animate(false)}>{image.motion ? "Animuj ponownie" : "Animuj"}</Button>
          {image.motion_clip && <Button variant="quiet" onClick={() => animate(true)}>Animuj z żywym tłem</Button>}
          <Button variant="quiet" onClick={quote}>{image.motion_clip ? "Nowe żywe tło" : "Żywe tło (Kling)"}</Button>
        </div>
      )}
      {price && (
        <div className="quote">
          <p>
            Żywe tło ożywia obraz grafiki w Kling (ok. 5 s), a tekst i logo Studio nakłada jak zwykle.
            Cena: <strong>{price.usd === null ? "Higgsfield nie podał ceny" : `${usd(price.usd)} USD`}</strong>.
          </p>
          <div className="row">
            <Button onClick={() => animate(true, true)}>Zleć</Button>
            <Button variant="quiet" onClick={() => setPrice(null)}>Anuluj</Button>
          </div>
        </div>
      )}
      {error && <p className="status-error">{error}</p>}
    </div>
  );
}

const QUALITY: Record<VideoQuality, string> = {
  std: "Standard (Kling 3.0)",
  pro: "Pro (Kling 3.0 Pro, ostrzejszy obraz, droższy)",
};

function Video({ brandId, item, act, quality, onQuality }: {
  brandId: string; item: ProductionItem; act: ViewProps["act"]; quality: VideoQuality;
  onQuality: (quality: VideoQuality) => void;
}) {
  const video = item.video;
  const busy = video?.status === "generating";
  const [offer, setOffer] = useState<{ step: string; title: string; prompt: string; quote: VideoQuote } | null>(null);
  const [pricing, setPricing] = useState(false);
  const [error, setError] = useState("");
  const run = (step = "", prompt = "") => act(() => api.makeVideo(brandId, item.id, step, prompt));

  // Każde płatne zlecenie najpierw pokazuje wycenę; zleca dopiero „Zleć”.
  async function price(title: string, step: string, reset = "", scene?: number, prompt = "") {
    setPricing(true);
    setError("");
    try {
      setOffer({ step, title, prompt, quote: await api.videoQuote(brandId, item.id, reset, scene) });
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setPricing(false);
    }
  }

  return (
    <section id="wideo" className="card video">
      <div className="section-head">
        <div className="title-row">
          <h3>Wideo</h3>
          <Hint>
            <p>
              Reżyser wideo planuje ujęcia, OpenAI tworzy kadr każdej sceny w stylu marki (wzorce z Brandingu),
              ElevenLabs nagrywa lektora i muzykę, Higgsfield (Kling 3.0) ożywia kadry,
              a Studio montuje rolkę z napisami i logo. Przed każdym płatnym zleceniem zobaczysz wycenę. Poprawka
              jednej sceny nie generuje ponownie pozostałych.
            </p>
          </Hint>
        </div>
        <label className="field">
          <span className="field-label">Jakość klipów</span>
          <select value={quality} disabled={busy || offer !== null} onChange={(e) => onQuality(e.target.value as VideoQuality)}>
            {(Object.keys(QUALITY) as VideoQuality[]).map((key) => <option key={key} value={key}>{QUALITY[key]}</option>)}
          </select>
        </label>
      </div>

      {busy && <p className="notice notice-info">{video.stage || "Wideo powstaje"}… Dostaniesz powiadomienie, gdy rolka będzie gotowa.</p>}
      {video?.status === "failed" && <ErrorNotice message={video.error} />}
      {error && <ErrorNotice message={error} />}
      {video?.music_note && !busy && <p className="notice notice-info">{video.music_note}</p>}
      {offer && (
        <div className="quote">
          <h4>{offer.title}: wycena</h4>
          <table>
            <tbody>
              {offer.quote.lines.map((line) => (
                <tr key={line.label}>
                  <td>{line.label}</td>
                  <td>{line.usd === null ? line.note : `${usd(line.usd)} USD`}</td>
                </tr>
              ))}
              <tr className="quote-total"><td>Razem około</td><td>{usd(offer.quote.total)} USD</td></tr>
            </tbody>
          </table>
          <p className="muted">
            Jakość klipów: {QUALITY[offer.quote.quality]}. Klipy wycenia Higgsfield, lektora i muzykę cennik Studio.
            Długość scen to szacunek, dokładna wyjdzie z nagrania lektora.
            {offer.quote.all_ai && " Wycena zakłada klip AI w każdej scenie: jeśli Reżyser użyje Twoich materiałów, wyjdzie taniej."}
          </p>
          <div className="row">
            <Button onClick={() => { const { step, prompt } = offer; setOffer(null); run(step, prompt); }}>
              Zleć za ok. {usd(offer.quote.total)} USD
            </Button>
            <Button variant="quiet" onClick={() => setOffer(null)}>Anuluj</Button>
          </div>
        </div>
      )}

      {video?.ready && !busy && (
        <div className="video-player">
          <video controls preload="metadata" src={api.videoUrl(brandId, item.id, video.updated_at)} />
          <p className="muted">Długość: {video.duration.toFixed(1).replace(".", ",")} s{video.edited && video.edit_ready && " · Twój montaż"}</p>
        </div>
      )}

      {!busy && !offer && (
        <div className="row">
          {!video?.ready && (
            <Button disabled={pricing} onClick={() => price(video ? "Dokończ wideo" : "Przygotuj wideo", "")}>
              {pricing ? "Wyceniam…" : video ? "Dokończ wideo" : "Przygotuj wideo"}
            </Button>
          )}
          {video?.ready && <Link className="button button-primary" to={`${item.id}/montaz`}>Otwórz w edytorze</Link>}
          {video?.ready && (
            <a className="button button-secondary" href={api.videoUrl(brandId, item.id, video.updated_at, true)}>Pobierz MP4</a>
          )}
          {video && video.scenes.length > 0 && (
            <>
              {!video.edited && (
                <Button variant="quiet" disabled={pricing}
                  onClick={() => price("Nowy lektor", "/voice/again", "voice")}>Nowy lektor (po zmianie tekstu)</Button>
              )}
              {video.ready && video.music_note && (
                <Button variant="quiet" disabled={pricing} onClick={() => price("Muzyka", "/music", "music")}>Dodaj muzykę</Button>
              )}
              {video.ready && <Button variant="quiet" onClick={() => run("/montage")}>Zmontuj ponownie</Button>}
            </>
          )}
        </div>
      )}

      {video?.edited && !busy && (
        <p className="notice notice-info">
          {!video.edit_ready && "Masz zmiany w edytorze, których nie ma jeszcze w tym pliku. Zapisz w edytorze nową wersję. "}
          Rolka ma Twój montaż. Nagrania i cięcia zmieniasz w edytorze, a nowego lektora zamówisz po powrocie do wersji Załogi.
        </p>
      )}

      {!busy && !offer && !video?.edited && <OwnRecordings brandId={brandId} item={item} act={act} />}

      {video && video.scenes.length > 0 && (
        <ol className="video-scenes">
          {video.scenes.map((scene) => (
            <li key={scene.index} className={scene.frame ? "with-frame" : ""}>
              {scene.frame && (
                <img className="scene-frame" src={api.frameUrl(brandId, item.id, scene.index, video.updated_at)}
                  alt={`Kadr sceny ${scene.index + 1}`} />
              )}
              <div className="scene-body">
                <div>
                  <strong>Scena {scene.index + 1}</strong>
                  {scene.duration > 0 && <span className="muted"> · {scene.duration.toFixed(1).replace(".", ",")} s</span>}
                  <span className="muted"> · {scene.recording ? "własne nagranie" : scene.source === "material" ? "materiał z biblioteki" : "klip AI"}</span>
                  {scene.status === "done" && <Badge tone="ok">Gotowe</Badge>}
                  {scene.status === "failed" && <Badge tone="error">Błąd</Badge>}
                </div>
                {scene.voice && <p>„{scene.voice}”</p>}
                <p className="muted">{scene.visual}</p>
                {scene.error && <p className="status-error">{scene.error}</p>}
                {!busy && !offer && scene.status !== "pending" && (
                  <Button variant="quiet" disabled={pricing}
                    onClick={() => price(`Scena ${scene.index + 1}`, `/scenes/${scene.index}/again`, "clip", scene.index)}>
                    {scene.status === "failed" ? "Spróbuj ponownie"
                      : scene.source === "material" ? "Zamień na klip AI" : "Nowe ujęcie"}
                  </Button>
                )}
              </div>
            </li>
          ))}
        </ol>
      )}
      {video?.ready && !busy && (
        <VisualReviewPanel brandId={brandId} item={item} kind="video" act={act}
          onFix={(scene, prompt) => price(`Scena ${scene}`, `/scenes/${scene - 1}/again`, "clip", scene - 1, prompt)} />
      )}
    </section>
  );
}

const REVIEW_UNIT: Record<ReviewKind, string> = { graphics: "Grafika", video: "Scena" };

function VisualReviewPanel({ brandId, item, kind, act, onFix }: {
  brandId: string; item: ProductionItem; kind: ReviewKind; act: ViewProps["act"];
  onFix: (target: number, prompt: string) => void;
}) {
  const review = item.reviews[kind];
  const running = review?.status === "generating";
  const tone = (score: number) => (score >= 85 ? "ok" : score >= 70 ? "warn" : "error");

  return (
    <div className="visual-review">
      <div className="section-head">
        <div className="title-row">
          <h4>Ocena wizualna</h4>
          <Hint>
            <p>
              GPT-6.3 Astra ogląda {kind === "graphics" ? "gotowe grafiki" : "klatki każdej sceny"} obok wzorców stylu
              marki i wskazuje, co poprawić. Kilka centów za ocenę.
            </p>
          </Hint>
        </div>
        {!running && (
          <Button variant="secondary" onClick={() => act(() => api.reviewVisually(brandId, item.id, kind))}>
            {review ? "Oceń ponownie" : "Oceń wizualnie"}
          </Button>
        )}
      </div>
      {running && <p className="notice notice-info">GPT ogląda materiał. Dostaniesz powiadomienie z wynikiem.</p>}
      {review?.status === "failed" && <ErrorNotice message={review.error} />}
      {review?.status === "done" && (
        <>
          {review.outdated && <p className="notice notice-info">Materiał zmienił się po ocenie. Oceń ponownie, żeby sprawdzić poprawki.</p>}
          <p><Badge tone={tone(review.score)}>{review.score}/100</Badge> {review.summary}</p>
          {review.issues.length > 0 && (
            <ul className="review-issues">
              {review.issues.map((issue, index) => (
                <li key={index}>
                  <strong>{issue.target ? `${REVIEW_UNIT[kind]} ${issue.target}` : "Całość"}:</strong> {issue.problem}
                  {issue.fix && <span className="muted"> {issue.fix}</span>}
                  {issue.prompt && issue.target && (
                    <Button variant="quiet" onClick={() => onFix(issue.target as number, issue.prompt)}>
                      {kind === "graphics" ? "Popraw tło" : "Popraw ujęcie"}
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </div>
  );
}

function Alternative({ draft, review, onChoose }: {
  draft: Draft; review?: ProductionItem["review"]; onChoose: () => void;
}) {
  return (
    <section className="card alternative">
      <div className="section-head">
        <div>
          <h3>Druga propozycja {review?.score !== undefined && <Badge tone={review.passed ? "ok" : "warn"}>{review.score}/100</Badge>}</h3>
          <p className="hook">{draft.hook}</p>
          {draft.slides.length > 0 && <p className="muted">{draft.slides.map((slide) => slide.headline).join(" · ")}</p>}
          {draft.script.length > 0 && <p className="muted">{draft.script.map((scene) => scene.voice).join(" ")}</p>}
          {review?.issues && review.issues.length > 0 && <p className="muted">Uwagi kontroli: {review.issues.join("; ")}</p>}
        </div>
        <Button variant="secondary" onClick={onChoose}>Wybierz tę propozycję</Button>
      </div>
    </section>
  );
}

function Checks({ review }: { review: ProductionItem["review"] }) {
  // Szkice sprzed wersji 0.16.1 mają tylko ocenę Strażnika marki, bez listy kontroli.
  const checks: ReviewCheck[] = review.checks ?? [{
    agent: "brand_guardian", name: "Strażnik marki", passed: Boolean(review.passed), score: review.score ?? 0,
    summary: review.summary ?? "", issues: review.issues ?? [],
  }];
  return (
    <div id="kontrola" className="checks">
      {checks.map((check) => {
        const clean = check.passed && check.issues.length === 0;
        return (
          <details key={check.agent} className="fold">
            <summary>
              <ScoreRing score={check.score} size={34} />
              <strong>{check.name}{check.model && <span className="muted small"> {check.model}</span>}</strong>
              {clean ? <Badge tone="ok">Bez uwag</Badge> : <Badge tone="warn">Uwagi: {check.issues.length}</Badge>}
            </summary>
            {check.summary && <p>{check.summary}</p>}
            {check.issues.length > 0 && <ul>{check.issues.map((issue) => <li key={issue}>{issue}</li>)}</ul>}
          </details>
        );
      })}
    </div>
  );
}

function DraftView({ brandId, draft, video }: { brandId: string; draft: Draft; video: boolean }) {
  const { data: library } = useLoad(() => api.media(brandId, "", ""), [brandId]);
  const nameOfAsset = (id: number) => library?.assets.find((asset) => asset.id === id)?.filename ?? `Materiał #${id}`;
  return (
    <section className="card draft">
      <h3>Hak</h3>
      <p className="hook">{draft.hook}</p>
      {video && draft.script.length > 0 && (
        <>
          <h3>Scenariusz</h3>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Czas</th><th>Co widać</th><th>Głos</th><th>Napis</th></tr></thead>
              <tbody>
                {draft.script.map((scene, index) => (
                  <tr key={index}><td>{scene.time}</td><td>{scene.visual}</td><td>{scene.voice}</td><td>{scene.on_screen}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
      {!video && draft.slides.length > 0 && (
        <>
          <h3>Slajdy</h3>
          <ol className="slides">
            {draft.slides.map((slide, index) => <li key={index}><strong>{slide.headline}</strong><span>{slide.body}</span></li>)}
          </ol>
        </>
      )}
      <h3>Opis posta</h3>
      <p className="pre">{draft.caption}</p>
      {draft.cta && <p><strong>CTA:</strong> {draft.cta}</p>}
      {draft.hashtags.length > 0 && <p className="tags">{draft.hashtags.join(" ")}</p>}
      {draft.notes && <><h3>Wskazówki realizacyjne</h3><p className="pre">{draft.notes}</p></>}
      {draft.materials.length > 0 && (
        <>
          <h3>Materiały do wykorzystania</h3>
          <ul>
            {draft.materials.map((id) => (
              <li key={id}><a href={api.mediaUrl(brandId, id)} target="_blank" rel="noreferrer">{nameOfAsset(id)}</a></li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}

function DraftEditor({ draft, video, onSave, onCancel }: {
  draft: Draft; video: boolean; onSave: (draft: Draft) => void; onCancel: () => void;
}) {
  const [value, setValue] = useState(draft);
  const set = (change: Partial<Draft>) => setValue({ ...value, ...change });

  return (
    <section className="card draft">
      <Field label="Hak" value={value.hook} onChange={(hook) => set({ hook })} maxLength={250} />
      {video && value.script.map((scene, index) => (
        <fieldset key={index} className="scene-edit">
          <legend className="field-label">Scena {index + 1} ({scene.time})</legend>
          <Field label="Co widać" value={scene.visual} maxLength={400}
            onChange={(visual) => set({ script: value.script.map((s, i) => (i === index ? { ...s, visual } : s)) })} />
          <Field label="Głos" multiline value={scene.voice} maxLength={600}
            onChange={(voice) => set({ script: value.script.map((s, i) => (i === index ? { ...s, voice } : s)) })} />
          <Field label="Napis" value={scene.on_screen} maxLength={150}
            onChange={(on_screen) => set({ script: value.script.map((s, i) => (i === index ? { ...s, on_screen } : s)) })} />
        </fieldset>
      ))}
      {!video && value.slides.map((slide, index) => (
        <fieldset key={index} className="scene-edit">
          <legend className="field-label">Slajd {index + 1}</legend>
          <Field label="Nagłówek" value={slide.headline} maxLength={120}
            onChange={(headline) => set({ slides: value.slides.map((s, i) => (i === index ? { ...s, headline } : s)) })} />
          <Field label="Tekst" multiline value={slide.body} maxLength={500}
            onChange={(body) => set({ slides: value.slides.map((s, i) => (i === index ? { ...s, body } : s)) })} />
        </fieldset>
      ))}
      <Field label="Opis posta" multiline value={value.caption} onChange={(caption) => set({ caption })} maxLength={2200} />
      <Field label="CTA" value={value.cta} onChange={(cta) => set({ cta })} maxLength={200} />
      <Field label="Hashtagi" value={value.hashtags.join(" ")} hint="Oddziel spacjami."
        onChange={(text) => set({ hashtags: text.split(/\s+/).filter(Boolean) })} />
      <div className="row">
        <Button onClick={() => onSave(value)}>Zapisz poprawki</Button>
        <Button variant="quiet" onClick={onCancel}>Anuluj</Button>
      </div>
    </section>
  );
}

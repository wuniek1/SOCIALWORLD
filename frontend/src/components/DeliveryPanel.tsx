import { useState } from "react";
import { api } from "../api";
import { formatDateTime } from "../format";
import { useLoad } from "../useLoad";
import type { DeliveryConsent, Publication, PublishingOverview } from "../types";
import { PlatformMark } from "./PlatformMark";
import { Button, Drawer, ErrorNotice, Hint, Loading } from "./ui";

const TIKTOK_MUSIC = "https://www.tiktok.com/legal/page/global/music-usage-confirmation/en";
const TIKTOK_BRANDED = "https://www.tiktok.com/legal/page/global/bc-policy/en";
const PRIVACY: Record<string, string> = {
  PUBLIC_TO_EVERYONE: "Wszyscy",
  MUTUAL_FOLLOW_FRIENDS: "Znajomi",
  FOLLOWER_OF_CREATOR: "Obserwujący",
  SELF_ONLY: "Tylko ja",
};
/** Serwisy, w których Studio może włączyć oznaczenie AI. Na LinkedIn nie ma takiego pola. */
const AI_LABELS = ["instagram", "facebook", "youtube", "tiktok"];

type Props = {
  brandId: string; publication: Publication; onClose: () => void; onSent: (overview: PublishingOverview) => void;
};

/** Ostatni krok przed publikacją: podgląd tego, co wyjdzie, wybory wymagane przez serwis i zgoda. */
export function DeliveryPanel({ brandId, publication, onClose, onSent }: Props) {
  const { data: preview, error } = useLoad(() => api.deliveryPreview(brandId, publication.id), [brandId, publication.id]);
  const [consent, setConsent] = useState<DeliveryConsent>({
    when: "scheduled", ai_label: true, visibility: "public", made_for_kids: false,
    privacy: "", comments: false, duet: false, stitch: false, commercial: "none",
  });
  const [busy, setBusy] = useState(false);
  const [sendError, setSendError] = useState("");
  const set = (change: Partial<DeliveryConsent>) => setConsent({ ...consent, ...change });

  const { platform } = publication;
  const when = preview?.can_schedule ? consent.when : "now";
  const inbox = platform === "tiktok" && preview?.kind === "photo" && consent.ai_label;
  const tiktok = platform === "tiktok" && !inbox;
  const incomplete = tiktok && (!consent.privacy || (consent.commercial === "brand_content" && consent.privacy === "SELF_ONLY"));

  async function send() {
    setBusy(true);
    setSendError("");
    try {
      onSent(await api.deliver(brandId, publication.id, { ...consent, when }));
    } catch (e) {
      setSendError((e as Error).message);
      setBusy(false);
    }
  }

  const action = inbox ? "Wyślij szkic do TikToka" : when === "now" ? "Opublikuj teraz" : "Zleć publikację";
  return (
    <Drawer label={`Publikacja: ${publication.title}`} title={publication.title} onClose={onClose}
      avatar={<PlatformMark platform={platform} />}
      kicker={preview && <>Konto: <strong>{preview.account}</strong>{preview.username !== preview.account && ` (${preview.username})`}</>}
      footer={<Button disabled={!preview || busy || incomplete} onClick={send}>{busy ? "Zlecam…" : action}</Button>}>
      {(error || sendError) && <ErrorNotice message={error || sendError} />}
      {!preview ? !error && <Loading /> : (
        <div className="delivery">
          {preview.media.length > 0 && (
            <div className="delivery-media">
              {preview.media.map((url, index) => preview.kind === "video"
                ? <video key={url} src={url} controls preload="metadata" />
                : <img key={url} src={url} alt={`Grafika ${index + 1} z ${preview.media.length}`} />)}
            </div>
          )}
          <p className="delivery-caption">{preview.caption}</p>

          <fieldset>
            <legend>Kiedy</legend>
            <label className="check"><input type="radio" name="when" checked={when === "scheduled"} disabled={!preview.can_schedule}
              onChange={() => set({ when: "scheduled" })} />
              W terminie: {formatDateTime(publication.scheduled_at)}{!preview.can_schedule && " (już minął)"}</label>
            <label className="check"><input type="radio" name="when" checked={when === "now"} onChange={() => set({ when: "now" })} />
              Od razu</label>
          </fieldset>

          {platform === "youtube" && (
            <fieldset>
              <legend>YouTube</legend>
              <label className="field"><span className="field-label">Widoczność</span>
                <select value={consent.visibility} onChange={(e) => set({ visibility: e.target.value as DeliveryConsent["visibility"] })}>
                  <option value="public">Publiczny</option>
                  <option value="unlisted">Niepubliczny (z linkiem)</option>
                  <option value="private">Prywatny</option>
                </select></label>
              <Check label="Film jest przeznaczony dla dzieci" checked={consent.made_for_kids} onChange={(made_for_kids) => set({ made_for_kids })} />
            </fieldset>
          )}

          {tiktok && (
            <fieldset>
              <legend>TikTok</legend>
              <label className="field"><span className="field-label">Kto zobaczy</span>
                <select value={consent.privacy} onChange={(e) => set({ privacy: e.target.value })}>
                  <option value="" disabled>Wybierz…</option>
                  {preview.tiktok_privacy.map((level) => (
                    <option key={level.key} value={level.key} disabled={level.key === "SELF_ONLY" && consent.commercial === "brand_content"}>
                      {PRIVACY[level.key] ?? level.name}</option>
                  ))}
                </select></label>
              <Check label="Pozwól komentować" checked={consent.comments} onChange={(comments) => set({ comments })} />
              {preview.kind === "video" && (
                <>
                  <Check label="Pozwól na duety" checked={consent.duet} onChange={(duet) => set({ duet })} />
                  <Check label="Pozwól na Stitch" checked={consent.stitch} onChange={(stitch) => set({ stitch })} />
                </>
              )}
              <label className="field"><span className="field-label">Treść promocyjna</span>
                <select value={consent.commercial} onChange={(e) => set({ commercial: e.target.value as DeliveryConsent["commercial"] })}>
                  <option value="none">Nie promuje marki ani produktu</option>
                  <option value="brand_organic">Promuje moją markę („Treść promocyjna”)</option>
                  <option value="brand_content">Płatna współpraca z inną marką („Płatne partnerstwo”)</option>
                </select></label>
            </fieldset>
          )}

          {AI_LABELS.includes(platform) ? (
            <div className="title-row">
              <Check label="Oznacz jako treść stworzoną z pomocą AI" checked={consent.ai_label} onChange={(ai_label) => set({ ai_label })} />
              <Hint><p>Serwisy wymagają oznaczenia realistycznych obrazów i filmów z AI. Wyłącz je tylko wtedy, gdy materiał
                nie zawiera takich treści.</p></Hint>
            </div>
          ) : <p className="muted small">LinkedIn nie przyjmuje oznaczenia AI z zewnątrz. Jeśli materiał go wymaga, dopisz je w opisie.</p>}

          {inbox && (
            <p className="notice notice-info">TikTok nie przyjmuje z zewnątrz gotowych zdjęć oznaczonych jako AI. Wyślemy szkic do skrzynki
              w aplikacji TikTok, a tam wybierzesz widoczność i opublikujesz.</p>
          )}
          {platform === "tiktok" && (
            <p className="muted small">Publikując, zgadzasz się na{" "}
              {consent.commercial === "brand_content" && <><a href={TIKTOK_BRANDED} target="_blank" rel="noreferrer">zasady treści sponsorowanych</a> i </>}
              <a href={TIKTOK_MUSIC} target="_blank" rel="noreferrer">zasady używania muzyki</a> TikToka.</p>
          )}
        </div>
      )}
    </Drawer>
  );
}

function Check({ label, checked, onChange }: { label: string; checked: boolean; onChange: (value: boolean) => void }) {
  return <label className="check"><input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} /> {label}</label>;
}

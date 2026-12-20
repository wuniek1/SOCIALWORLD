import { useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import {
  AudienceSection, BasicsSection, ChannelsSection, EMPTY_BRAND, LookSection, VoiceSection, missingFor, applyChange, type BrandChange,
  type SectionProps,
} from "../components/BrandSections";
import { TeamPreview } from "../components/TeamPreview";
import { useCatalog } from "../catalog";
import { Button, ErrorNotice, Field } from "../components/ui";
import type { BrandInput } from "../types";

type WizardStep = { key: string; title: string; lead: string; Section?: (props: SectionProps) => JSX.Element };

const STEPS: WizardStep[] = [
  { key: "basics", title: "Nazwa i czym się zajmujesz", lead: "Od tego zaczyna się cała praca zespołu.", Section: BasicsSection },
  { key: "audience", title: "Odbiorcy i rynek", lead: "Do kogo mówisz i w jakim języku.", Section: AudienceSection },
  { key: "voice", title: "Głos marki", lead: "Jak marka brzmi i czego unika.", Section: VoiceSection },
  { key: "look", title: "Wygląd", lead: "Trzy kolory, które będą wracać w materiałach.", Section: LookSection },
  { key: "channels", title: "Co i gdzie publikujesz", lead: "Na tej podstawie dobierzemy zespół.", Section: ChannelsSection },
  { key: "accounts", title: "Twoje konta", lead: "Masz już konta tej marki? Wklej linki. Nie masz jeszcze kont? Przejdź dalej. Dodasz je później w zakładce „Moje konta”." },
  { key: "team", title: "Twój zespół startowy", lead: "Tylu agentów potrzeba, żeby od pierwszego dnia pracować na dobrym poziomie. Skład zmienisz w każdej chwili." },
];

export function BrandWizard() {
  const navigate = useNavigate();
  const [index, setIndex] = useState(0);
  const [value, setValue] = useState<BrandInput>(EMPTY_BRAND);
  const [team, setTeam] = useState<string[]>([]);
  const [accounts, setAccounts] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const step = STEPS[index];
  const last = index === STEPS.length - 1;

  useEffect(() => {
    if (step.key === "team") api.starterTeam(value.formats).then(setTeam, (e: Error) => setError(e.message));
  }, [step.key, value.formats]);

  const set = (change: BrandChange) => setValue((current) => applyChange(current, change));

  async function next(event: FormEvent) {
    event.preventDefault();
    const missing = missingFor(step.key, value);
    if (missing) return setError(missing);
    setError("");
    if (!last) return setIndex(index + 1);
    setSaving(true);
    try {
      const links = value.platforms
        .filter((platform) => accounts[platform]?.trim())
        .map((platform) => ({ platform, address: accounts[platform].trim() }));
      const brand = await api.createBrand(value, links);
      navigate(`/marka/${brand.id}/marka?nowa=1`);
    } catch (e) {
      setError((e as Error).message);
      setSaving(false);
    }
  }

  return (
    <form className="wizard" onSubmit={next} noValidate>
      <p className="wizard-count">Krok {index + 1} z {STEPS.length}</p>
      <div className="wizard-bar" aria-hidden><span style={{ width: `${((index + 1) / STEPS.length) * 100}%` }} /></div>
      <h1>{step.title}</h1>
      <p className="lead">{step.lead}</p>

      <div className="card">
        {step.Section && <step.Section value={value} set={set} />}
        {step.key === "accounts" && (
          <AccountLinks platforms={value.platforms} links={accounts}
            onChange={(platform, link) => setAccounts((current) => ({ ...current, [platform]: link }))} />
        )}
        {step.key === "team" && <TeamPreview keys={team} />}
      </div>

      {error && <ErrorNotice message={error} />}

      <div className="wizard-actions">
        {index > 0 && (
          <Button type="button" variant="secondary" onClick={() => { setError(""); setIndex(index - 1); }}>
            Wstecz
          </Button>
        )}
        <Button type="submit" disabled={saving}>
          {last ? (saving ? "Tworzę markę…" : `Utwórz markę z zespołem (${team.length})`) : "Dalej"}
        </Button>
      </div>
    </form>
  );
}

function AccountLinks({ platforms, links, onChange }: {
  platforms: string[];
  links: Record<string, string>;
  onChange: (platform: string, link: string) => void;
}) {
  const catalog = useCatalog();
  return (
    <>
      {catalog.platforms.filter((platform) => platforms.includes(platform.key)).map((platform) => (
        <Field key={platform.key} label={`${platform.name} (opcjonalnie)`} value={links[platform.key] ?? ""}
          onChange={(link) => onChange(platform.key, link)} maxLength={300}
          placeholder={`Link do konta marki na ${platform.name}`} />
      ))}
    </>
  );
}

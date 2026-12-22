import { useState, type FormEvent } from "react";
import { OWN_TASKS } from "../agents";
import type { OwnAgentInput, OwnTask } from "../types";
import { Button, ChoiceGrid, ErrorNotice, Field } from "./ui";

const TASKS = Object.entries(OWN_TASKS).map(([key, { name, hint }]) => ({ key, name, hint }));
export const EMPTY_AGENT: OwnAgentInput = { name: "", duty: "", task: "check", instructions: "" };

/** Gotowe przykłady: wypełniają formularz, a treść dopasowujesz do marki. */
const EXAMPLES: OwnAgentInput[] = [
  {
    name: "Ekspert prawny", task: "check", duty: "Pilnuje, żeby materiał nie udawał porady prawnej i nie obiecywał wyniku.",
    instructions: "Sprawdzasz twierdzenia o prawie, terminach i procedurach. Wskazujesz zdania, które brzmią jak porada w konkretnej sprawie albo obiecują wynik, i proponujesz bezpieczną wersję. Gdy temat tego wymaga, prosisz o zdanie odsyłające do specjalisty.",
  },
  {
    name: "Głos odbiorcy", task: "check", duty: "Czyta szkic oczami osoby, do której mówi marka.",
    instructions: "Oceniasz, czy ktoś z grupy odbiorców zatrzyma się na pierwszym zdaniu, zrozumie całość bez wiedzy branżowej i poczuje, że to o nim. Wskazujesz miejsca niejasne, nudne albo protekcjonalne i proponujesz prostsze słowa.",
  },
  {
    name: "Felietonista", task: "author", duty: "Pisze osobiste historie w pierwszej osobie.",
    instructions: "Piszesz jak w dobrym felietonie: jedna scena z życia, jeden wniosek, zero morałów. Zaczynasz od konkretnego obrazu albo dialogu. Zdania są krótkie, do powiedzenia na głos. Nie wymyślasz faktów o marce ani o prawdziwych osobach.",
  },
];

type Props = { initial: OwnAgentInput; submitLabel: string; examples?: boolean; onSubmit: (value: OwnAgentInput) => Promise<void> };

export function OwnAgentForm({ initial, submitLabel, examples, onSubmit }: Props) {
  const [value, setValue] = useState(initial);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (change: Partial<OwnAgentInput>) => setValue({ ...value, ...change });
  const unchanged = JSON.stringify(value) === JSON.stringify(initial);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const clean = { ...value, name: value.name.trim(), duty: value.duty.trim(), instructions: value.instructions.trim() };
    if (clean.name.length < 2) return setError("Nadaj agentowi nazwę.");
    if (clean.duty.length < 5) return setError("Napisz jednym zdaniem, za co agent odpowiada.");
    if (clean.instructions.length < 20) return setError("Opisz w instrukcji, jak agent ma pracować (co najmniej 20 znaków).");
    setBusy(true);
    setError("");
    try {
      await onSubmit(clean);
      setValue(clean);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="agent-form" onSubmit={submit} noValidate>
      {examples && (
        <div className="chips">
          <span className="muted small">Zacznij od przykładu:</span>
          {EXAMPLES.map((example) => (
            <button key={example.name} type="button" className="chip" onClick={() => { setValue(example); setError(""); }}>{example.name}</button>
          ))}
        </div>
      )}
      <Field label="Nazwa" value={value.name} onChange={(name) => set({ name })} maxLength={60} placeholder="np. Ekspert prawny" />
      <p className="field-label">Co robi</p>
      <ChoiceGrid multiple={false} options={TASKS} selected={[value.task]} onToggle={(task) => set({ task: task as OwnTask })} />
      <Field label="Za co odpowiada" value={value.duty} onChange={(duty) => set({ duty })} maxLength={200}
        hint="Jedno zdanie, które zobaczysz na liście Załogi." />
      <Field label="Instrukcja" multiline value={value.instructions} onChange={(instructions) => set({ instructions })} maxLength={4000}
        hint="Jak ma pracować i na co zwracać uwagę. Brand DNA i pamięć marki zna bez tego." />
      {error && <ErrorNotice message={error} />}
      <Button type="submit" disabled={busy || unchanged}>{busy ? "Zapisuję…" : submitLabel}</Button>
    </form>
  );
}

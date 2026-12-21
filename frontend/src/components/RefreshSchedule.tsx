import { useState } from "react";
import { api } from "../api";
import { WEEKDAYS, formatDateTime } from "../format";
import { useLoad } from "../useLoad";
import { Button, ErrorNotice } from "./ui";

const MAX_DAYS = 2;

export function RefreshSchedule({ brandId }: { brandId: string }) {
  const { data, setData, error } = useLoad(() => api.refreshSettings(brandId), [brandId]);
  const [draft, setDraft] = useState<{ days: number[]; time: string } | null>(null);
  const [message, setMessage] = useState({ text: "", error: false });
  if (error) return <ErrorNotice message={error} />;
  if (!data) return null;
  const value = draft ?? { days: data.days, time: data.time };
  const changed = value.days.join() !== data.days.join() || value.time !== data.time;
  const change = (next: Partial<typeof value>) => { setDraft({ ...value, ...next }); setMessage({ text: "", error: false }); };

  function toggle(day: number) {
    const days = value.days.includes(day) ? value.days.filter((d) => d !== day) : [...value.days, day].sort();
    if (days.length <= MAX_DAYS) change({ days });
  }

  async function save() {
    try {
      setData(await api.saveRefreshSettings(brandId, value));
      setDraft(null);
      setMessage({ text: "Zapisano", error: false });
    } catch (e) {
      setMessage({ text: (e as Error).message, error: true });
    }
  }

  return (
    <section className="card refresh-schedule">
      <h2>Samoczynne odświeżanie</h2>
      <p className="muted">
        Studio samo pobierze nowe dane Twoich kont i konkurencji w wybrane dni (najwyżej {MAX_DAYS} w tygodniu),
        gdy jest włączone, i da znać powiadomieniem. Instagram, TikTok i Facebook kosztują (Apify), YouTube jest
        bezpłatny. Budżet marki obowiązuje.
      </p>
      <div className="weekday-picker" role="group" aria-label="Dni odświeżania">
        {WEEKDAYS.map((day, index) => {
          const on = value.days.includes(index);
          return (
            <button key={day} type="button" className={`chip${on ? " chip-on" : ""}`} aria-pressed={on}
              disabled={!on && value.days.length >= MAX_DAYS} onClick={() => toggle(index)}>
              {day.slice(0, 3)}
            </button>
          );
        })}
      </div>
      <div className="row refresh-row">
        {value.days.length > 0 && (
          <label className="field">
            <span className="field-label">O godzinie</span>
            <input type="time" value={value.time} onChange={(e) => change({ time: e.target.value })} />
          </label>
        )}
        <Button variant="secondary" disabled={!changed} onClick={save}>Zapisz</Button>
        {message.text && <span className={message.error ? "status-error" : "status-ok"} role="status">{message.text}</span>}
      </div>
      <p className="muted">
        {value.days.length ? `Odświeżanie: ${value.days.map((d) => WEEKDAYS[d]).join(" i ")}.` : "Odświeżanie wyłączone."}
        {data.last_run_at && ` Ostatnio: ${formatDateTime(data.last_run_at)}. ${data.last_result}`}
      </p>
    </section>
  );
}

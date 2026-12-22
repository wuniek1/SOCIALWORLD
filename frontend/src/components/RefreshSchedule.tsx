import { useState } from "react";
import { api } from "../api";
import { WEEKDAYS, formatDateTime } from "../format";
import { useLoad } from "../useLoad";
import { Icon } from "./Icon";
import { Button, ErrorNotice, Popover } from "./ui";

const MAX_DAYS = 2;
const short = (day: number) => WEEKDAYS[day].slice(0, 3);

/** Samoczynne odświeżanie kont: mały przycisk ze stanem pod tytułem modułu, ustawienia w okienku. */
export function RefreshSchedule({ brandId }: { brandId: string }) {
  const { data, setData, error } = useLoad(() => api.refreshSettings(brandId), [brandId]);
  const [draft, setDraft] = useState<{ days: number[]; time: string } | null>(null);
  const [failure, setFailure] = useState("");
  if (error) return <ErrorNotice message={error} />;
  if (!data) return null;
  const value = draft ?? { days: data.days, time: data.time };
  const changed = value.days.join() !== data.days.join() || value.time !== data.time;
  const change = (next: Partial<typeof value>) => { setDraft({ ...value, ...next }); setFailure(""); };

  function toggle(day: number) {
    const days = value.days.includes(day) ? value.days.filter((d) => d !== day) : [...value.days, day].sort();
    if (days.length <= MAX_DAYS) change({ days });
  }

  async function save(close: () => void) {
    try {
      setData(await api.saveRefreshSettings(brandId, value));
      setDraft(null);
      close();
    } catch (e) {
      setFailure((e as Error).message);
    }
  }

  return (
    <Popover label={<>
      <Icon name="refresh" size={15} />
      {data.days.length ? `Odświeżanie: ${data.days.map(short).join(" i ")}, ${data.time}` : "Odświeżanie wyłączone"}
      <Icon name="down" size={14} />
    </>}>
      {(close) => (
        <>
          <p><strong>Samoczynne odświeżanie</strong></p>
          <div className="weekday-picker" role="group" aria-label={`Dni odświeżania, najwyżej ${MAX_DAYS}`}>
            {WEEKDAYS.map((day, index) => {
              const on = value.days.includes(index);
              return (
                <button key={day} type="button" className={`chip${on ? " chip-on" : ""}`} aria-pressed={on} aria-label={day}
                  disabled={!on && value.days.length >= MAX_DAYS} onClick={() => toggle(index)}>
                  {short(index)}
                </button>
              );
            })}
          </div>
          <div className="row">
            <input type="time" className="time-input" aria-label="Godzina" value={value.time} disabled={value.days.length === 0}
              onChange={(e) => change({ time: e.target.value })} />
            <Button disabled={!changed} onClick={() => save(close)}>Zapisz</Button>
          </div>
          {failure && <ErrorNotice message={failure} />}
          <p className="muted small">
            Najwyżej {MAX_DAYS} dni w tygodniu, gdy Studio jest włączone. Instagram, TikTok i Facebook kosztują (Apify),
            YouTube jest bezpłatny. Budżet marki obowiązuje.
          </p>
          {data.last_run_at && <p className="muted small">Ostatnio: {formatDateTime(data.last_run_at)}. {data.last_result}</p>}
        </>
      )}
    </Popover>
  );
}

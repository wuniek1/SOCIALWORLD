import { useState } from "react";
import { api } from "../api";
import { formatDateTime } from "../format";
import { useLoad } from "../useLoad";
import type { RefreshSettings } from "../types";
import { Button, ErrorNotice } from "./ui";

const FREQUENCIES: [RefreshSettings["frequency"], string][] = [
  ["off", "Wyłączone"], ["daily", "Codziennie"], ["weekly", "Co tydzień"],
];

export function RefreshSchedule({ brandId }: { brandId: string }) {
  const { data, setData, error } = useLoad(() => api.refreshSettings(brandId), [brandId]);
  const [draft, setDraft] = useState<{ frequency: string; time: string } | null>(null);
  const [message, setMessage] = useState({ text: "", error: false });
  if (error) return <ErrorNotice message={error} />;
  if (!data) return null;
  const value = draft ?? { frequency: data.frequency, time: data.time };
  const changed = value.frequency !== data.frequency || value.time !== data.time;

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
        Studio samo pobierze nowe dane Twoich kont i konkurencji, gdy jest włączone, i da znać powiadomieniem.
        Instagram, TikTok i Facebook kosztują (Apify), YouTube jest bezpłatny. Budżet marki obowiązuje.
      </p>
      <div className="row refresh-row">
        <label className="field">
          <span className="field-label">Jak często</span>
          <select value={value.frequency} onChange={(e) => { setDraft({ ...value, frequency: e.target.value }); setMessage({ text: "", error: false }); }}>
            {FREQUENCIES.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select>
        </label>
        {value.frequency !== "off" && (
          <label className="field">
            <span className="field-label">O godzinie</span>
            <input type="time" value={value.time} onChange={(e) => { setDraft({ ...value, time: e.target.value }); setMessage({ text: "", error: false }); }} />
          </label>
        )}
        <Button variant="secondary" disabled={!changed} onClick={save}>Zapisz</Button>
        {message.text && <span className={message.error ? "status-error" : "status-ok"} role="status">{message.text}</span>}
      </div>
      {data.last_run_at && (
        <p className="muted">Ostatnio: {formatDateTime(data.last_run_at)}. {data.last_result}</p>
      )}
    </section>
  );
}

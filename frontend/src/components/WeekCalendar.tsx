import { useState, type DragEvent } from "react";
import { Link } from "react-router-dom";
import type { CalendarEvent } from "../types";

const HOUR_PX = 34;
const MIN_BOX_MINUTES = 65; // krótkie zdarzenie i tak dostaje dwie linijki tekstu
const SNAP_MINUTES = 15;
const KINDS: Record<CalendarEvent["kind"], { symbol: string; name: string }> = {
  publish: { symbol: "▲", name: "Publikacja" },
  production: { symbol: "◆", name: "Produkcja" },
  auto: { symbol: "↻", name: "Automat" },
  decision: { symbol: "●", name: "Twoja decyzja" },
};
const dayName = new Intl.DateTimeFormat("pl-PL", { weekday: "short" });
const clock = new Intl.DateTimeFormat("pl-PL", { hour: "2-digit", minute: "2-digit" });

type Placed = CalendarEvent & { begin: Date; lane: number; lanes: number };

const boxMinutes = (event: CalendarEvent) => Math.max(event.minutes, MIN_BOX_MINUTES);

/** Zdarzenia jednego dnia rozłożone na tory: obok siebie stoją tylko te, które się nakładają. */
function placeDay(events: CalendarEvent[]): Placed[] {
  const sorted = events.map((e) => ({ ...e, begin: new Date(e.start), lane: 0, lanes: 1 }))
    .sort((a, b) => a.begin.getTime() - b.begin.getTime());
  let group: Placed[] = [];
  let ends: number[] = [];
  for (const event of sorted) {
    const start = event.begin.getTime();
    if (ends.every((end) => end <= start)) [group, ends] = [[], []];
    const free = ends.findIndex((end) => end <= start);
    event.lane = free === -1 ? ends.length : free;
    ends[event.lane] = start + boxMinutes(event) * 60_000;
    group.push(event);
    group.forEach((item) => { item.lanes = ends.length; });
  }
  return sorted;
}

type Props = {
  monday: string;
  events: CalendarEvent[];
  /** Przeniesienie zaplanowanej publikacji na nowy termin (przeciągnięcie w kalendarzu). */
  onMove: (publication: number, when: Date) => Promise<void>;
};

export function WeekCalendar({ monday, events, onMove }: Props) {
  const [dragged, setDragged] = useState<{ publication: number; grab: number } | null>(null);
  const [message, setMessage] = useState("");
  const [year, month, day] = monday.split("-").map(Number);
  const days = Array.from({ length: 7 }, (_, i) => new Date(year, month - 1, day + i));
  const hours = events.map((e) => new Date(e.start));
  const first = Math.min(8, ...hours.map((h) => h.getHours()));
  const last = Math.max(21, ...events.map((e) => {
    const start = new Date(e.start);
    return Math.min(24, start.getHours() + Math.ceil((start.getMinutes() + boxMinutes(e)) / 60));
  }));
  const now = new Date();
  const sameDay = (a: Date, b: Date) => a.toDateString() === b.toDateString();
  const offset = (moment: Date) => ((moment.getHours() - first) * 60 + moment.getMinutes()) * (HOUR_PX / 60);

  function drop(event: DragEvent<HTMLOListElement>, date: Date) {
    event.preventDefault();
    if (!dragged) return;
    const top = event.clientY - event.currentTarget.getBoundingClientRect().top - dragged.grab;
    const minutes = Math.round(((top / HOUR_PX) * 60) / SNAP_MINUTES) * SNAP_MINUTES;
    const when = new Date(date.getFullYear(), date.getMonth(), date.getDate(), first, Math.max(0, minutes));
    setDragged(null);
    if (when <= new Date()) {
      setMessage("Publikacji nie da się przenieść w przeszłość.");
      return;
    }
    setMessage(`Przenoszę na ${when.toLocaleString("pl-PL", { weekday: "long", hour: "2-digit", minute: "2-digit" })}…`);
    onMove(dragged.publication, when).then(() => setMessage(""), (e: Error) => setMessage(e.message));
  }

  return (
    <section className="calendar card" aria-labelledby="calendar-title">
      <header className="calendar-head">
        <h2 id="calendar-title">Kalendarz fali</h2>
        <ul className="calendar-legend" aria-label="Legenda">
          {Object.entries(KINDS).map(([kind, info]) => (
            <li key={kind}><span className={`cal-swatch cal-${kind}`} aria-hidden />{info.symbol} {info.name}</li>
          ))}
        </ul>
      </header>
      <p className="calendar-hint" aria-live="polite">
        {message || "Zaplanowaną publikację ▲ przeciągniesz na inny dzień i godzinę. Termin zmienisz też w High Tide."}
      </p>
      <div className="calendar-scroll">
        <div className="calendar-grid" style={{ ["--hours" as string]: last - first }}>
          <div className="calendar-hours" aria-hidden>
            {Array.from({ length: last - first }, (_, i) => <span key={i}>{first + i}:00</span>)}
          </div>
          {days.map((date) => {
            const today = sameDay(date, now);
            const placed = placeDay(events.filter((e) => sameDay(new Date(e.start), date)));
            return (
              <div key={date.toISOString()} className={`calendar-day ${today ? "calendar-today" : ""}`}>
                <h3>{dayName.format(date)} <span>{date.getDate()}</span></h3>
                <ol className={`calendar-body ${dragged ? "calendar-drop" : ""}`}
                  onDragOver={(event) => dragged && event.preventDefault()}
                  onDrop={(event) => drop(event, date)}
                  aria-label={date.toLocaleDateString("pl-PL", { weekday: "long", day: "numeric", month: "long" })}>
                  {today && now.getHours() >= first && now.getHours() < last && (
                    <li className="calendar-now" style={{ top: offset(now) }} aria-label={`Teraz, ${clock.format(now)}`} />
                  )}
                  {placed.map((event) => (
                    <li
                      key={`${event.kind}-${event.start}-${event.title}`}
                      className={`cal-event cal-${event.kind} ${event.publication ? "cal-movable" : ""}`}
                      draggable={event.publication !== null}
                      onDragStart={(drag) => {
                        if (event.publication === null) return;
                        drag.dataTransfer.effectAllowed = "move";
                        const box = drag.currentTarget.getBoundingClientRect();
                        setDragged({ publication: event.publication, grab: drag.clientY - box.top });
                      }}
                      onDragEnd={() => setDragged(null)}
                      style={{
                        top: offset(event.begin),
                        height: boxMinutes(event) * (HOUR_PX / 60) - 3,
                        left: `${(event.lane / event.lanes) * 100}%`,
                        width: `${100 / event.lanes}%`,
                      }}
                    >
                      <Link to={event.link} draggable={false} title={`${event.title}${event.detail ? ` · ${event.detail}` : ""}`}>
                        <span className="visually-hidden">{KINDS[event.kind].name}: </span>
                        <span aria-hidden>{KINDS[event.kind].symbol} </span>
                        <time>{clock.format(event.begin)}</time> {event.title}
                      </Link>
                    </li>
                  ))}
                </ol>
              </div>
            );
          })}
        </div>
        {events.length === 0 && (
          <p className="calendar-empty">W tym tygodniu nic nie zaplanowano. Zaplanuj publikację w High Tide albo ustaw automaty.</p>
        )}
      </div>
    </section>
  );
}

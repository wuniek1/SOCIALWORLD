import { Link } from "react-router-dom";
import type { CalendarEvent } from "../types";

const HOUR_PX = 44;
const MIN_BOX_MINUTES = 55; // krótkie zdarzenie i tak dostaje dwie linijki tekstu
const KINDS: Record<CalendarEvent["kind"], { symbol: string; name: string }> = {
  publish: { symbol: "▲", name: "Publikacja" },
  production: { symbol: "◆", name: "Produkcja" },
  auto: { symbol: "↻", name: "Automat" },
  decision: { symbol: "●", name: "Twoja decyzja" },
};
const dayName = new Intl.DateTimeFormat("pl-PL", { weekday: "short" });
const clock = new Intl.DateTimeFormat("pl-PL", { hour: "2-digit", minute: "2-digit" });

type Placed = CalendarEvent & { begin: Date; lane: number; lanes: number };

/** Zdarzenia jednego dnia rozłożone na tory, żeby nachodzące na siebie stały obok siebie. */
function placeDay(events: CalendarEvent[]): Placed[] {
  const sorted = events.map((e) => ({ ...e, begin: new Date(e.start), lane: 0, lanes: 1 }))
    .sort((a, b) => a.begin.getTime() - b.begin.getTime());
  const ends: number[] = [];
  for (const event of sorted) {
    const start = event.begin.getTime();
    const free = ends.findIndex((end) => end <= start);
    event.lane = free === -1 ? ends.length : free;
    ends[event.lane] = start + Math.max(event.minutes, MIN_BOX_MINUTES) * 60_000;
  }
  sorted.forEach((event) => { event.lanes = ends.length; });
  return sorted;
}

export function WeekCalendar({ monday, events }: { monday: string; events: CalendarEvent[] }) {
  const [year, month, day] = monday.split("-").map(Number);
  const days = Array.from({ length: 7 }, (_, i) => new Date(year, month - 1, day + i));
  const hours = events.map((e) => new Date(e.start));
  const first = Math.min(8, ...hours.map((h) => h.getHours()));
  const last = Math.max(21, ...events.map((e) => {
    const end = new Date(new Date(e.start).getTime() + Math.max(e.minutes, MIN_BOX_MINUTES) * 60_000);
    return Math.min(24, end.getHours() + (end.getMinutes() ? 1 : 0));
  }));
  const now = new Date();
  const sameDay = (a: Date, b: Date) => a.toDateString() === b.toDateString();
  const offset = (moment: Date) => ((moment.getHours() - first) * 60 + moment.getMinutes()) * (HOUR_PX / 60);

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
                <ol className="calendar-body" aria-label={date.toLocaleDateString("pl-PL", { weekday: "long", day: "numeric", month: "long" })}>
                  {today && now.getHours() >= first && now.getHours() < last && (
                    <li className="calendar-now" style={{ top: offset(now) }} aria-label={`Teraz, ${clock.format(now)}`} />
                  )}
                  {placed.map((event) => (
                    <li
                      key={`${event.kind}-${event.start}-${event.title}`}
                      className={`cal-event cal-${event.kind}`}
                      style={{
                        top: offset(event.begin),
                        height: Math.max(event.minutes, MIN_BOX_MINUTES) * (HOUR_PX / 60) - 3,
                        left: `${(event.lane / event.lanes) * 100}%`,
                        width: `${100 / event.lanes}%`,
                      }}
                    >
                      <Link to={event.link} title={`${event.title}${event.detail ? ` · ${event.detail}` : ""}`}>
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

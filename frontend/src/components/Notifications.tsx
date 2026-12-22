import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { formatDateTime } from "../format";
import { CHANGE_EVENT } from "../live";
import type { AppNotification } from "../types";
import { Button } from "./ui";

const POLL_MS = 10_000;
const TOAST_MS = 8_000;
const GROUP_FROM = 3;
const MODULES: Record<AppNotification["kind"], string> = {
  report: "Virtual Hunter", refresh: "Virtual Hunter", topics: "Amber Finder", production: "Wave Studio",
  publishing: "High Tide", lessons: "High Tide",
};

type SystemState = "unsupported" | "default" | "granted" | "denied";
type State = {
  items: AppNotification[];
  unread: number;
  system: SystemState;
  markRead: () => void;
  remove: (id?: number) => void;
  enableSystem: () => void;
};

const NotificationsContext = createContext<State | null>(null);
const EVENT = "studio-notification";

/** Ekran, który pokazuje dane z pracy w tle, odświeża się sam, gdy ta praca się skończy. */
export function useOnNotification(kind: AppNotification["kind"], brandId: string, handler: () => void) {
  const latest = useRef(handler);
  latest.current = handler;
  useEffect(() => {
    const listener = (event: Event) => {
      const note = (event as CustomEvent<AppNotification>).detail;
      if (note.kind === kind && note.brand_id === brandId) latest.current();
    };
    window.addEventListener(EVENT, listener);
    return () => window.removeEventListener(EVENT, listener);
  }, [kind, brandId]);
}
/** Kilka powiadomień naraz – jeden dymek zamiast stosu. */
function grouped(items: AppNotification[]): AppNotification {
  const errors = items.filter((note) => note.tone === "error").length;
  return {
    ...items[0],
    id: -items[0].id,
    tone: errors ? "error" : "ok",
    title: errors ? `${items.length} powiadomień, w tym ${errors} do sprawdzenia` : `${items.length} zadania zakończone`,
    body: items.map((note) => note.title).join(" · "),
    link: "",
  };
}

const systemState = (): SystemState => ("Notification" in window ? Notification.permission : "unsupported");

export function NotificationsProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<AppNotification[]>([]);
  const [unread, setUnread] = useState(0);
  const [toasts, setToasts] = useState<AppNotification[]>([]);
  const [system, setSystem] = useState<SystemState>(systemState);
  const last = useRef<number | null>(null);

  const dismiss = useCallback((id: number) => setToasts((list) => list.filter((t) => t.id !== id)), []);

  useEffect(() => {
    let stopped = false;
    let busy = false;
    async function poll() {
      if (busy) return;
      busy = true;
      try {
        const feed = await api.notifications(last.current ?? 0);
        if (stopped) return;
        setUnread(feed.unread);
        if (last.current === null) {
          setItems(feed.items);
        } else if (feed.items.length) {
          setItems((list) => [...feed.items, ...list].slice(0, 30));
          const fresh = feed.items.length >= GROUP_FROM ? [grouped(feed.items)] : feed.items;
          setToasts((list) => [...fresh, ...list].slice(0, 3));
          fresh.forEach((toast) => {
            if (toast.tone !== "error") window.setTimeout(() => dismiss(toast.id), TOAST_MS);
          });
          feed.items.forEach((note) => {
            window.dispatchEvent(new CustomEvent(EVENT, { detail: note }));
            if (systemState() === "granted" && document.hidden) new Notification(note.title, { body: note.body });
          });
        }
        last.current = Math.max(last.current ?? 0, ...feed.items.map((note) => note.id));
      } catch {
        /* Studio chwilowo niedostępne – spróbujemy przy kolejnym sprawdzeniu */
      } finally {
        busy = false;
      }
    }
    poll();
    const timer = window.setInterval(poll, POLL_MS);
    window.addEventListener(CHANGE_EVENT, poll);
    return () => { stopped = true; window.clearInterval(timer); window.removeEventListener(CHANGE_EVENT, poll); };
  }, [dismiss]);

  const value: State = {
    items,
    unread,
    system,
    markRead: () => {
      if (unread === 0) return;
      api.readNotifications().then((feed) => { setUnread(feed.unread); setItems(feed.items); }, () => undefined);
    },
    remove: (id) => {
      const action = id === undefined ? api.clearNotifications() : api.removeNotification(id);
      action.then((feed) => { setUnread(feed.unread); setItems(feed.items); }, () => undefined);
      setToasts((list) => (id === undefined ? [] : list.filter((note) => note.id !== id)));
    },
    enableSystem: () => {
      if (system !== "default") return;
      Notification.requestPermission().then(setSystem);
    },
  };

  return (
    <NotificationsContext.Provider value={value}>
      {children}
      <div className="toasts" role="status" aria-live="polite">
        {toasts.map((note) => (
          <div key={note.id} className={`toast toast-${note.tone}`}>
            <strong>{note.title}</strong>
            {note.body && <span className="clamp-4" title={note.body}>{note.body}</span>}
            <div className="row">
              {note.link && <Link to={note.link} className="button button-secondary" onClick={() => dismiss(note.id)}>Zobacz</Link>}
              <Button variant="quiet" onClick={() => dismiss(note.id)}>Zamknij</Button>
            </div>
          </div>
        ))}
      </div>
    </NotificationsContext.Provider>
  );
}

function useNotifications(): State {
  const state = useContext(NotificationsContext);
  if (!state) throw new Error("NotificationsProvider is missing");
  return state;
}

const BELL = (
  <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden>
    <path d="M6 8a6 6 0 1 1 12 0c0 7 3 9 3 9H3s3-2 3-9" /><path d="M10.3 21a1.9 1.9 0 0 0 3.4 0" />
  </svg>
);

export function NotificationBell() {
  const { items, unread, system, markRead, remove, enableSystem } = useNotifications();
  const [open, setOpen] = useState(false);
  const [fresh, setFresh] = useState<Set<number>>(new Set());

  function toggle() {
    if (!open) {
      setFresh(new Set(items.filter((note) => !note.read).map((note) => note.id)));
      markRead();
    }
    setOpen(!open);
  }

  useEffect(() => {
    if (!open) return;
    const close = (event: KeyboardEvent) => event.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [open]);

  const groups = [...new Set(items.map((note) => MODULES[note.kind]))];

  return (
    <>
      <button type="button" className="bell" aria-expanded={open} onClick={toggle}
        aria-label={unread ? `Powiadomienia, ${unread} nowe` : "Powiadomienia"}>
        {BELL}
        {unread > 0 && <span className="bell-count" aria-hidden>{unread}</span>}
      </button>
      {open && <div className="drawer-backdrop" onClick={() => setOpen(false)} aria-hidden />}
      {open && (
        <section className="notification-panel" role="dialog" aria-modal="true" aria-label="Powiadomienia">
          <header className="section-head">
            <h2>Powiadomienia</h2>
            <div className="row">
              {items.length > 0 && <Button variant="secondary" onClick={() => remove()}>Wyczyść wszystkie</Button>}
              <Button variant="quiet" onClick={() => setOpen(false)} autoFocus>Zamknij</Button>
            </div>
          </header>
          {items.length === 0 && <p className="muted">Na razie nic nowego.</p>}
          {groups.map((group) => (
            <div key={group}>
              <h3>{group}</h3>
              <ul>
                {items.filter((note) => MODULES[note.kind] === group).map((note) => (
                  <li key={note.id} className={`note-${note.tone} ${fresh.has(note.id) ? "note-unread" : ""}`}>
                    <strong>{note.tone === "error" ? "! " : ""}{note.title}</strong>
                    {note.body && <span className="clamp-4" title={note.body}>{note.body}</span>}
                    <span className="muted">{note.brand} · {formatDateTime(note.created_at)}</span>
                    <div className="note-actions">
                      {note.link && <Link to={note.link} onClick={() => setOpen(false)}>Zobacz</Link>}
                      <Button variant="quiet" onClick={() => remove(note.id)} aria-label={`Usuń: ${note.title}`}>Usuń</Button>
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          ))}
          <footer>
            {system === "default" && (
              <Button variant="secondary" onClick={enableSystem}>Pokazuj też powiadomienia Windows</Button>
            )}
            {system === "granted" && <p className="muted">Powiadomienia Windows są włączone, gdy Studio działa w tle.</p>}
            {system === "denied" && (
              <p className="muted">Powiadomienia Windows są zablokowane w przeglądarce. Włączysz je w ustawieniach strony.</p>
            )}
          </footer>
        </section>
      )}
    </>
  );
}

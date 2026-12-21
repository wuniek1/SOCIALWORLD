import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { formatDateTime } from "../format";
import type { AppNotification } from "../types";
import { Button } from "./ui";

const POLL_MS = 10_000;
const TOAST_MS = 15_000;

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
    async function poll() {
      try {
        const feed = await api.notifications(last.current ?? 0);
        if (stopped) return;
        setUnread(feed.unread);
        if (last.current === null) {
          setItems(feed.items);
        } else if (feed.items.length) {
          setItems((list) => [...feed.items, ...list].slice(0, 30));
          setToasts((list) => [...feed.items, ...list].slice(0, 3));
          feed.items.forEach((note) => {
            window.dispatchEvent(new CustomEvent(EVENT, { detail: note }));
            window.setTimeout(() => dismiss(note.id), TOAST_MS);
            if (systemState() === "granted" && document.hidden) new Notification(note.title, { body: note.body });
          });
        }
        last.current = Math.max(last.current ?? 0, ...feed.items.map((note) => note.id));
      } catch {
        /* Studio chwilowo niedostępne – spróbujemy przy kolejnym sprawdzeniu */
      }
    }
    poll();
    const timer = window.setInterval(poll, POLL_MS);
    return () => { stopped = true; window.clearInterval(timer); };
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
            {note.body && <span>{note.body}</span>}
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

export function NotificationBell({ className }: { className: string }) {
  const { items, unread, system, markRead, remove, enableSystem } = useNotifications();
  const [open, setOpen] = useState(false);

  function toggle() {
    if (!open) markRead();
    setOpen(!open);
  }

  useEffect(() => {
    if (!open) return;
    const close = (event: KeyboardEvent) => event.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [open]);

  return (
    <>
      <button type="button" className={`bell ${className}`} aria-expanded={open} onClick={toggle}
        aria-label={unread ? `Powiadomienia, ${unread} nowe` : "Powiadomienia"}>
        <span className="nav-icon" aria-hidden>🔔</span>Powiadomienia
        {unread > 0 && <span className="bell-count">{unread}</span>}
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
          {items.length === 0 ? <p className="muted">Na razie nic nowego.</p> : (
            <ul>
              {items.map((note) => (
                <li key={note.id} className={`note-${note.tone}`}>
                  <strong>{note.title}</strong>
                  {note.body && <span>{note.body}</span>}
                  <span className="muted">{formatDateTime(note.created_at)}</span>
                  <div className="note-actions">
                    {note.link && <Link to={note.link} onClick={() => setOpen(false)}>Zobacz</Link>}
                    <Button variant="quiet" onClick={() => remove(note.id)} aria-label={`Usuń: ${note.title}`}>Usuń</Button>
                  </div>
                </li>
              ))}
            </ul>
          )}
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

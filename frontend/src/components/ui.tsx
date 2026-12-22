import { useEffect, useLayoutEffect, useRef, useState, type ButtonHTMLAttributes, type KeyboardEvent, type ReactNode } from "react";
import { Icon, type IconName } from "./Icon";

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "quiet" };

export function Button({ variant = "primary", className = "", ...props }: ButtonProps) {
  return <button className={`button button-${variant} ${className}`} {...props} />;
}

/** Mały przycisk z samą ikoną; nazwa jest w podpowiedzi i dla czytników ekranu. */
export function IconButton({ icon, label, className = "", ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { icon: IconName; label: string }) {
  return (
    <button type="button" className={`icon-button ${className}`} aria-label={label} title={label} {...props}>
      <Icon name={icon} size={17} />
    </button>
  );
}

type HeaderProps = { title: string; lead?: string; action?: ReactNode; kicker?: string; meta?: ReactNode };

/** Nagłówek ekranu: tytuł, jedno zdanie i (meta) małe ustawienia modułu pod tytułem. */
export function PageHeader({ title, lead, action, kicker, meta }: HeaderProps) {
  return (
    <header className="page-header">
      <div>
        {kicker && <p className="kicker">{kicker}</p>}
        <h1>{title}</h1>
        {lead && <p className="lead">{lead}</p>}
        {meta && <div className="page-meta">{meta}</div>}
      </div>
      {action}
    </header>
  );
}

type TabsProps<K extends string> = {
  label: string; tabs: readonly (readonly [K, string, number?])[]; value: K; onChange: (key: K) => void; children?: ReactNode;
};

/** Zakładki ekranu z opcjonalną liczbą pozycji; children trafiają na prawy koniec paska. */
export function Tabs<K extends string>({ label, tabs, value, onChange, children }: TabsProps<K>) {
  return (
    <div className="tabs-bar">
      <div className="tabs" role="tablist" aria-label={label}>
        {tabs.map(([key, name, count]) => (
          <button key={key} type="button" role="tab" aria-selected={value === key}
            className={`tab ${value === key ? "tab-active" : ""}`} onClick={() => onChange(key)}>
            {name}{count !== undefined && <span className="tab-count">{count.toLocaleString("pl-PL")}</span>}
          </button>
        ))}
      </div>
      {children}
    </div>
  );
}

export type Section<K extends string> = { key: K; name: string; detail?: string };

/** Ustawienia w sekcjach: lista po lewej, po prawej tylko wybrana sekcja, więc nic nie trzeba przewijać. */
export function Sections<K extends string>({ label, sections, value, onChange, children }: {
  label: string; sections: Section<K>[]; value: K; onChange: (key: K) => void; children: ReactNode;
}) {
  return (
    <div className="sections">
      <nav className="sections-nav" aria-label={label}>
        {sections.map((section) => (
          <button key={section.key} type="button" aria-current={section.key === value ? "true" : undefined}
            className="section-link" onClick={() => onChange(section.key)}>
            <strong>{section.name}</strong>
            {section.detail && <span>{section.detail}</span>}
          </button>
        ))}
      </nav>
      <div>{children}</div>
    </div>
  );
}

/** Przycisk, który otwiera małe okienko z ustawieniami albo wyjaśnieniem. Zamyka je Esc i kliknięcie obok. */
export function Popover({ label, name, className = "pill", align = "left", children }: {
  label: ReactNode; name?: string; className?: string; align?: "left" | "right"; children: ReactNode | ((close: () => void) => ReactNode);
}) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const opener = useRef<HTMLButtonElement>(null);
  const close = () => { setOpen(false); opener.current?.focus({ preventScroll: true }); };

  useEffect(() => {
    if (!open) return;
    const outside = (event: PointerEvent) => { if (!root.current?.contains(event.target as Node)) setOpen(false); };
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, [open]);

  return (
    <div className="popover" ref={root} onKeyDown={(event) => {
      if (event.key !== "Escape" || !open) return;
      event.preventDefault(); // Esc zamyka tylko okienko, a nie panel, w którym ono jest
      event.stopPropagation();
      close();
    }}>
      <button ref={opener} type="button" className={className} aria-label={name} title={name} aria-expanded={open}
        onClick={() => setOpen(!open)}>{label}</button>
      {open && <div className={`popover-panel popover-${align}`}>{typeof children === "function" ? children(close) : children}</div>}
    </div>
  );
}

/** Wyjaśnienie pod znakiem zapytania: jest pod ręką, ale nie zajmuje ekranu. */
export function Hint({ children }: { children: ReactNode }) {
  return <Popover label="?" name="Wyjaśnienie" className="hint">{children}</Popover>;
}

type DrawerProps = {
  title: ReactNode; label: string; avatar?: ReactNode; kicker?: ReactNode; onClose: () => void; wide?: boolean;
  tools?: ReactNode; footer?: ReactNode; children: ReactNode;
};

/** Panel szczegółów z prawej strony: lista zostaje na miejscu, a Esc albo kliknięcie obok zamyka panel. */
export function Drawer({ title, label, avatar, kicker, onClose, wide, tools, footer, children }: DrawerProps) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const element = dialog.current;
    if (!element || element.open) return;
    element.showModal();
    // W formularzu zaczynamy od pierwszego pola, a w podglądzie od samego panelu, bez zaznaczania przypadkowego linku.
    (element.querySelector<HTMLElement>("form :is(input, textarea)") ?? element).focus();
  }, []);

  return (
    <dialog ref={dialog} className={`drawer${wide ? " drawer-wide" : ""}`} tabIndex={-1} aria-label={label} onClose={onClose}
      onPointerDown={(event) => { if (event.target === dialog.current) dialog.current.close(); }}>
      <div className="drawer-body">
        <header className="drawer-head">
          {avatar}
          <div className="drawer-title">
            {kicker && <div className="drawer-kicker">{kicker}</div>}
            <h2>{title}</h2>
          </div>
          <div className="drawer-tools">
            {tools}
            <IconButton icon="close" label="Zamknij" onClick={() => dialog.current?.close()} />
          </div>
        </header>
        <div className="drawer-content">{children}</div>
        {footer && <footer className="drawer-foot">{footer}</footer>}
      </div>
    </dialog>
  );
}

/** Usuwanie w dwóch krokach: pierwsze kliknięcie pyta, drugie usuwa. */
export function ConfirmButton({ label, question, confirm = "Tak, usuń", onConfirm, disabled }: {
  label: string; question: string; confirm?: string; onConfirm: () => void; disabled?: boolean;
}) {
  const [asking, setAsking] = useState(false);
  if (!asking) return <Button type="button" variant="quiet" disabled={disabled} onClick={() => setAsking(true)}>{label}</Button>;
  return (
    <span className="row confirm" role="group" aria-label={question}>
      <span>{question}</span>
      <Button type="button" variant="secondary" autoFocus onClick={() => { setAsking(false); onConfirm(); }}>{confirm}</Button>
      <Button type="button" variant="quiet" onClick={() => setAsking(false)}>Nie</Button>
    </span>
  );
}

type FieldProps = {
  label: string;
  hint?: string;
  value: string;
  onChange: (value: string) => void;
  multiline?: boolean;
  placeholder?: string;
  maxLength?: number;
  autoFocus?: boolean;
};

const GROWS_BY_ITSELF = CSS.supports("field-sizing", "content");

/** Pole tekstowe, które rośnie razem z treścią, więc długi tekst nigdy nie jest ucięty.
 * Bez multiline zostaje jednym akapitem, a Enter zatwierdza formularz jak w zwykłym polu. */
export function Field({ label, hint, value, onChange, multiline, ...rest }: FieldProps) {
  const area = useRef<HTMLTextAreaElement>(null);
  useLayoutEffect(() => {
    if (GROWS_BY_ITSELF || !area.current) return;
    area.current.style.height = "auto";
    area.current.style.height = `${area.current.scrollHeight + 3}px`;
  }, [value]);

  function submitOnEnter(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (multiline || event.key !== "Enter" || event.nativeEvent.isComposing) return;
    event.preventDefault();
    event.currentTarget.form?.requestSubmit();
  }

  return (
    <label className="field">
      <span className="field-label">{label}</span>
      {hint && <span className="field-hint">{hint}</span>}
      <textarea ref={area} rows={multiline ? 3 : 1} className={multiline ? "" : "one-line"} value={value} onKeyDown={submitOnEnter}
        onChange={(e) => onChange(multiline ? e.target.value : e.target.value.replace(/\s*\n\s*/g, " "))} {...rest} />
    </label>
  );
}

type Choice = { key: string; name: string; hint?: string };

export function ChoiceGrid({
  options, selected, onToggle, multiple = true,
}: { options: Choice[]; selected: string[]; onToggle: (key: string) => void; multiple?: boolean }) {
  return (
    <div className="choice-grid" role={multiple ? "group" : "radiogroup"}>
      {options.map((option) => {
        const active = selected.includes(option.key);
        return (
          <button
            key={option.key}
            type="button"
            role={multiple ? "checkbox" : "radio"}
            aria-checked={active}
            className={`choice ${active ? "choice-active" : ""}`}
            onClick={() => onToggle(option.key)}
          >
            <span className="choice-mark" aria-hidden>{active ? "✓" : ""}</span>
            <span>
              <strong>{option.name}</strong>
              {option.hint && <small>{option.hint}</small>}
            </span>
          </button>
        );
      })}
    </div>
  );
}

export function Toggle({
  checked, onChange, label, disabled,
}: { checked: boolean; onChange: (value: boolean) => void; label: string; disabled?: boolean }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      className={`toggle ${checked ? "toggle-on" : ""}`}
      onClick={() => onChange(!checked)}
    >
      <span className="toggle-knob" />
      <span className="toggle-text">{checked ? "Wł." : "Wył."}</span>
    </button>
  );
}

export function Badge({ tone = "neutral", children }: { tone?: "neutral" | "ok" | "warn" | "error"; children: ReactNode }) {
  return <span className={`badge badge-${tone}`}>{children}</span>;
}

export function ErrorNotice({ message }: { message: string }) {
  return <p className="notice notice-error" role="alert">{message}</p>;
}

export function Loading() {
  return <p className="loading" aria-live="polite">Wczytuję…</p>;
}

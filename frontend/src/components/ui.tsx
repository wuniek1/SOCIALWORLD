import type { ButtonHTMLAttributes, ReactNode } from "react";

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "quiet" };

export function Button({ variant = "primary", className = "", ...props }: ButtonProps) {
  return <button className={`button button-${variant} ${className}`} {...props} />;
}

export function PageHeader({ title, lead, action, kicker }: { title: string; lead?: string; action?: ReactNode; kicker?: string }) {
  return (
    <header className="page-header">
      <div>
        {kicker && <p className="kicker">{kicker}</p>}
        <h1>{title}</h1>
        {lead && <p className="lead">{lead}</p>}
      </div>
      {action}
    </header>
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
  type?: string;
  autoFocus?: boolean;
};

export function Field({ label, hint, value, onChange, multiline, ...rest }: FieldProps) {
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      {hint && <span className="field-hint">{hint}</span>}
      {multiline ? (
        <textarea rows={4} value={value} onChange={(e) => onChange(e.target.value)} {...rest} />
      ) : (
        <input value={value} onChange={(e) => onChange(e.target.value)} {...rest} />
      )}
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

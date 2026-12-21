const numberFormat = new Intl.NumberFormat("pl-PL");
const compactFormat = new Intl.NumberFormat("pl-PL", { notation: "compact", maximumFractionDigits: 1 });
const dateFormat = new Intl.DateTimeFormat("pl-PL", { day: "numeric", month: "short", year: "numeric" });
const dateTimeFormat = new Intl.DateTimeFormat("pl-PL", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

export const formatNumber = (value: number | null | undefined) => (value == null ? "—" : numberFormat.format(value));
export const formatCompact = (value: number | null | undefined) => (value == null ? "ukryte" : compactFormat.format(value));
export const formatDate = (value: string) => dateFormat.format(new Date(value));
export const formatDateTime = (value: string) => dateTimeFormat.format(new Date(value));
export const formatRatio = (value: number | null) =>
  value == null ? "—" : `${value.toLocaleString("pl-PL", { maximumFractionDigits: 1 })}×`;
export const formatUsd = (value: number) =>
  new Intl.NumberFormat("pl-PL", {
    style: "currency", currency: "USD", minimumFractionDigits: 2, maximumFractionDigits: value > 0 && value < 0.1 ? 3 : 2,
  }).format(value);
export const decimalText = (value: number | null) => (value == null ? "" : String(value).replace(".", ","));
export const formatBytes = (bytes: number) => {
  const units = ["B", "KB", "MB", "GB", "TB"];
  let value = bytes;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${value.toLocaleString("pl-PL", { maximumFractionDigits: unit < 2 ? 0 : 1 })} ${units[unit]}`;
};

/** Dni tygodnia w kolejności API: 0 = poniedziałek. */
export const WEEKDAYS = ["poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota", "niedziela"];

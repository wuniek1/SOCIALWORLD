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

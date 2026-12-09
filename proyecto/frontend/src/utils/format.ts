import { parseBackendDate } from "@/utils/date";

export function formatShortDate(value: string): string {
  const date = parseBackendDate(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString("es-CO", { timeZone: "America/Bogota", day: "2-digit", month: "short", year: "numeric" });
}

export function formatFechaColombia(value: string): string {
  const date = parseBackendDate(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString("es-CO", { timeZone: "America/Bogota", day: "numeric", month: "long", year: "numeric" });
}

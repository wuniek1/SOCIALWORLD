import { api } from "./api";
import type { FontRole } from "./types";

const requested = new Set<string>();

/** Krój z listy do podglądu na ekranie: ten sam plik, z którego Studio składa grafiki. Wczytuje się przy pierwszym użyciu. */
export function fontFamily(name: string, role: FontRole): string {
  const family = `${name} ${role}`;
  if (!requested.has(family)) {
    requested.add(family);
    const face = new FontFace(family, `url("${api.fontUrl(name, role)}")`, { weight: "100 900" });
    document.fonts.add(face);
    face.load().catch(() => requested.delete(family));
  }
  return `"${family}", var(--title)`;
}

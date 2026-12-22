import { api } from "../api";
import type { BrandEmblem } from "../types";

/** Marka z logo: znak obok nazwy albo poziome logo zamiast napisu. Bez logo zostaje kropka w kolorze marki. */
export function BrandName({ id, name, color, logo }: { id: string; name: string; color?: string; logo: BrandEmblem | null }) {
  if (logo?.whole) return <img className="brand-logo" src={api.logoUrl(id, logo.kind, logo.version)} alt={name} title={name} />;
  return (
    <span className="brand-name">
      {logo ? <img className="brand-icon" src={api.logoUrl(id, logo.kind, logo.version)} alt="" />
        : <span className="brand-dot" style={{ background: color || "#1b1b18" }} />}
      <strong>{name}</strong>
    </span>
  );
}

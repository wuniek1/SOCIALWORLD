import { useState } from "react";
import { api } from "../api";
import { PlatformMark } from "./PlatformMark";

type Props = {
  brandId: string;
  kind: "channel" | "candidate" | "partner";
  account: { id: number; platform: string; thumbnail_url: string };
  name: string;
};

/** Zdjęcie profilowe ze znaczkiem serwisu w rogu. Gdy zdjęcia nie ma, inicjał konta. */
export function AccountAvatar({ brandId, kind, account, name }: Props) {
  const src = account.thumbnail_url && api.avatarUrl(brandId, kind, account.id, account.thumbnail_url);
  const [broken, setBroken] = useState("");
  const initial = name.match(/[\p{L}\p{N}]/u)?.[0].toLocaleUpperCase("pl") ?? "?";
  return (
    <span className="avatar">
      {src && src !== broken
        ? <img src={src} alt="" loading="lazy" onError={() => setBroken(src)} />
        : <span className="avatar-initial" aria-hidden>{initial}</span>}
      {account.platform && <PlatformMark platform={account.platform} />}
    </span>
  );
}

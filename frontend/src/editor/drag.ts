import type { PointerEvent } from "react";

/** Przeciąganie: przesunięcie w pikselach od miejsca naciśnięcia. Słuchamy okna, bo element może w trakcie zmienić wiersz.
 * name jest wspólna dla jednego przeciągnięcia, więc cofa się je jednym krokiem. */
export function dragging(event: PointerEvent, move: (dx: number, dy: number, name: string) => void, done?: () => void) {
  const { clientX, clientY, timeStamp } = event;
  let moved = false;
  const go = (now: globalThis.PointerEvent) => {
    if (!moved && Math.hypot(now.clientX - clientX, now.clientY - clientY) < 4) return;
    moved = true;
    move(now.clientX - clientX, now.clientY - clientY, `drag-${timeStamp}`);
  };
  const stop = () => {
    window.removeEventListener("pointermove", go);
    window.removeEventListener("pointerup", stop);
    window.removeEventListener("pointercancel", stop);
    if (moved) done?.();
  };
  window.addEventListener("pointermove", go);
  window.addEventListener("pointerup", stop);
  window.addEventListener("pointercancel", stop);
}

import type { Widget } from "./types";

export const MAX_WIDTH = 3;
export const MAX_HEIGHT = 3;

export function moveItem<T>(list: T[], from: number, to: number): T[] {
  if (from === to || from < 0 || to < 0 || from >= list.length || to >= list.length) return list;
  const copy = list.slice();
  const [it] = copy.splice(from, 1);
  copy.splice(to, 0, it);
  return copy;
}

/** Weiterschalten der Grösse: Breite 1→2→3→1. */
export function cycleWidth(w: Widget): Widget { return { ...w, width: (w.width % MAX_WIDTH) + 1 }; }
export function cycleHeight(w: Widget): Widget { return { ...w, height: (w.height % 2) + 1 }; }

export const widthClass = (w: number) => (w >= 3 ? "md:col-span-2 xl:col-span-3" : w === 2 ? "md:col-span-2" : "");
export const heightClass = (h: number) => (h >= 3 ? "row-span-3" : h === 2 ? "row-span-2" : "");

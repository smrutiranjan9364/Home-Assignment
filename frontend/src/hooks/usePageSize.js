import { useSyncExternalStore } from "react";

export const PAGE_SIZES = [10, 25, 50, 100];
export const sizeListeners = new Set();
export const readSize = () => {
  const n = Number(localStorage.getItem("trackpoint-page-size"));
  return PAGE_SIZES.includes(n) ? n : 10;
};
/* Rows-per-page preference shared by every table and remembered between visits. */
export function usePageSize() {
  const size = useSyncExternalStore((cb) => {
    sizeListeners.add(cb);
    return () => sizeListeners.delete(cb);
  }, readSize);
  const setSize = (n) => {
    localStorage.setItem("trackpoint-page-size", String(n));
    sizeListeners.forEach((cb) => cb());
  };
  return [size, setSize];
}

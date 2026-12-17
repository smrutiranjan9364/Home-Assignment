import { useEffect, useState, useSyncExternalStore } from "react";
import { api } from "../api/client";

export function useData(path, revision = 0) {
  const [data, setData] = useState(null),
    [error, setError] = useState(""),
    [loading, setLoading] = useState(true);
  useEffect(() => {
    let live = true;
    setError("");
    setLoading(true);
    api(path)
      .then((v) => {
        if (live) setData(v);
      })
      .catch((e) => {
        if (live) setError(e.message);
      })
      .finally(() => {
        if (live) setLoading(false);
      });
    return () => {
      live = false;
    };
  }, [path, revision]);
  return { data, error, loading };
}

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

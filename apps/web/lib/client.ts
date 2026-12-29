import { useSyncExternalStore } from "react";

const never = () => () => undefined;

/** A value only the browser knows, such as the URL fragment. Undefined during server render. */
export function useBrowser<T>(
  read: () => T,
  subscribe: (change: () => void) => () => void = never,
) {
  return useSyncExternalStore(subscribe, read, () => undefined);
}

export function onHashChange(change: () => void) {
  window.addEventListener("hashchange", change);
  return () => window.removeEventListener("hashchange", change);
}

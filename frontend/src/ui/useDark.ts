import { useSyncExternalStore } from "react";

const read = () => document.documentElement.classList.contains("dark");

function listen(changed: () => void) {
  const observer = new MutationObserver(changed);
  observer.observe(document.documentElement, { attributeFilter: ["class"] });
  return () => observer.disconnect();
}

/** Whether the dark theme is on, for things that are not drawn with CSS. */
export const useDark = () => useSyncExternalStore(listen, read);

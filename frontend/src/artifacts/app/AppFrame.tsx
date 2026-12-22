import { useEffect, useRef } from "react";

interface Props {
  html: string;
  title: string;
  onError?: (error: string) => void;
}

/**
 * Runs an app that an AI model or a person wrote. The frame has an address of its own, so the app
 * reaches neither this page nor the API, and its policy leaves it no way to send anything.
 */
export function AppFrame({ html, title, onError }: Props) {
  const frame = useRef<HTMLIFrameElement>(null);
  const tell = useRef(onError);
  tell.current = onError;
  useEffect(() => {
    const receive = (event: MessageEvent) => {
      const inside = frame.current?.contentWindow;
      // Messages of a frame that was here before do not count.
      if (!inside || event.source !== inside) return;
      if (event.data?.ready === true) inside.postMessage({ html }, "*");
      else if (typeof event.data?.error === "string") tell.current?.(event.data.error.slice(0, 500));
    };
    addEventListener("message", receive);
    return () => removeEventListener("message", receive);
  }, [html]);
  return (
    <iframe
      // An app cannot be taken back out of a frame, so each one starts in a new frame.
      key={html}
      ref={frame}
      title={title}
      src="/app-frame/index.html"
      sandbox="allow-scripts allow-forms"
      referrerPolicy="no-referrer"
      className="size-full border-0 bg-white"
    />
  );
}

const POLICY = "default-src 'none'; script-src 'unsafe-inline' 'unsafe-eval'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:";

/** A file that works without this server. It may still not load or send anything. */
export async function standalone(html: string): Promise<string> {
  const usesChart = /\bChart\b/.test(html);
  const chart = usesChart ? await (await fetch("/app-frame/chart.js")).text() : "";
  const head = `<meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="${POLICY}">${chart && `<script>${chart}</script>`}`;
  const place = /<head[^>]*>/i.exec(html) ?? /<html[^>]*>/i.exec(html) ?? /<!doctype[^>]*>/i.exec(html);
  const end = place ? place.index + place[0].length : 0;
  return html.slice(0, end) + head + html.slice(end);
}

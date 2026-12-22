import { useEffect, useRef, useState } from "react";

import type { Message } from "./tree";

export interface LiveAnswer {
  content: string;
  reasoning: string;
  queuePosition: number | null;
  /** What happens while there is no text: searching documents, or checking citations. */
  step: string;
}

type StreamEvent =
  | { type: "content" | "reasoning"; id: string; text: string }
  | { type: "queued"; id: string; position: number }
  | { type: "step"; id: string; step: string }
  | { type: "reset"; id: string }
  | { type: "ping" }
  | { type: "final"; message: Message };

const EMPTY: LiveAnswer = { content: "", reasoning: "", queuePosition: null, step: "" };
const NOT_ALLOWED = 4404;

export function applyEvent(answer: LiveAnswer, event: StreamEvent): LiveAnswer {
  switch (event.type) {
    case "content":
    case "reasoning":
      return { ...answer, queuePosition: null, step: "", [event.type]: answer[event.type] + event.text };
    case "queued":
      return { ...answer, queuePosition: event.position };
    case "step":
      return { ...answer, step: event.step };
    case "reset":
      return EMPTY;
    default:
      return answer;
  }
}

/** Follow an answer while it is written. Reconnects by itself and continues where it was. */
export function useLiveAnswer(messageId: string, onFinal: (message: Message) => void) {
  const [answer, setAnswer] = useState(EMPTY);
  const [connected, setConnected] = useState(true);
  const finish = useRef(onFinal);
  useEffect(() => {
    finish.current = onFinal;
  });

  useEffect(() => {
    let socket: WebSocket;
    let timer: ReturnType<typeof setTimeout>;
    let after = "0";
    let attempts = 0;
    let ended = false;
    const connect = () => {
      const scheme = location.protocol === "https:" ? "wss" : "ws";
      socket = new WebSocket(`${scheme}://${location.host}/ws/messages/${messageId}?after=${after}`);
      socket.onmessage = ({ data }) => {
        const event: StreamEvent = JSON.parse(data);
        attempts = 0;
        setConnected(true);
        if (event.type === "final") {
          ended = true;
          finish.current(event.message);
          return;
        }
        if ("id" in event) after = event.id;
        setAnswer((old) => applyEvent(old, event));
      };
      socket.onclose = ({ code }) => {
        if (ended || code === NOT_ALLOWED) return;
        setConnected(false);
        timer = setTimeout(connect, Math.min(10_000, 500 * 2 ** attempts));
        attempts += 1;
      };
    };
    connect();
    return () => {
      ended = true;
      clearTimeout(timer);
      socket.close();
    };
  }, [messageId]);

  return { answer, connected };
}

import type { Schema } from "@/api/client";

export type Message = Schema["Message"];

export interface Step {
  message: Message;
  /** Every version of this message, oldest first. */
  versions: Message[];
}

function childrenByParent(messages: Message[]): Map<string | null, Message[]> {
  const children = new Map<string | null, Message[]>();
  for (const message of messages) {
    const key = message.parent ?? null;
    children.set(key, [...(children.get(key) ?? []), message]);
  }
  return children;
}

/** The messages from the first one down to `currentId`, each with its other versions. */
export function currentBranch(messages: Message[], currentId: string | null | undefined): Step[] {
  const byId = new Map(messages.map((m) => [m.id, m]));
  const children = childrenByParent(messages);
  const steps: Step[] = [];
  let message = currentId ? byId.get(currentId) : messages.at(-1);
  while (message) {
    steps.unshift({ message, versions: children.get(message.parent ?? null) ?? [message] });
    message = message.parent ? byId.get(message.parent) : undefined;
  }
  return steps;
}

/** The end of the newest branch under a message, which is where to go when it is chosen. */
export function newestLeaf(messages: Message[], from: string): string {
  const children = childrenByParent(messages);
  let id = from;
  for (let next = children.get(id)?.at(-1); next; next = children.get(id)?.at(-1)) id = next.id;
  return id;
}

export const isActive = (message: Message) => message.status === "pending" || message.status === "streaming";

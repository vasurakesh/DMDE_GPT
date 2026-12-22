import type { Conversation } from "@/chat/queries";

const DAY = 86_400_000;

/** Sort chats, newest first, under headings such as Today and Yesterday. */
export function groupByAge(chats: Conversation[], now = new Date()): [string, Conversation[]][] {
  const midnight = new Date(now).setHours(0, 0, 0, 0);
  const label = (chat: Conversation) => {
    if (chat.is_pinned) return "Pinned";
    const time = new Date(chat.last_message_at).getTime();
    if (time >= midnight) return "Today";
    if (time >= midnight - DAY) return "Yesterday";
    if (time >= midnight - 7 * DAY) return "Last 7 days";
    if (time >= midnight - 30 * DAY) return "Last 30 days";
    return "Older";
  };
  const groups = new Map<string, Conversation[]>();
  for (const chat of chats) groups.set(label(chat), [...(groups.get(label(chat)) ?? []), chat]);
  return [...groups];
}

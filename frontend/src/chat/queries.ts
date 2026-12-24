import {
  type InfiniteData,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

import { api, type Schema } from "@/api/client";

import type { AnswerMode, Sources } from "./sources";
import type { Message } from "./tree";

export type Conversation = Schema["Conversation"];
export type AvailableModel = Schema["AvailableModel"];
export type ReasoningChoice = Schema["ReasoningChoiceEnum"];
type ConversationPage = Schema["PaginatedConversationList"];

export interface AnswerOptions {
  model: string | null;
  reasoning_level: ReasoningChoice;
}

const messagesKey = (id: string) => ["messages", id];
const conversationKey = (id: string) => ["conversation", id];

export function useConversations(search: string, project?: string) {
  return useInfiniteQuery({
    queryKey: ["conversations", search, project ?? null],
    queryFn: ({ pageParam }) => {
      const params = new URLSearchParams({ search, page: String(pageParam) });
      if (project) params.set("project", project);
      return api<ConversationPage>(`conversations?${params}`);
    },
    initialPageParam: 1,
    getNextPageParam: (last, pages) => (last.next ? pages.length + 1 : undefined),
    placeholderData: (old: InfiniteData<ConversationPage, number> | undefined) => old,
  });
}

export function useConversation(id: string) {
  return useQuery({
    queryKey: conversationKey(id),
    queryFn: () => api<Conversation>(`conversations/${id}`),
  });
}

export function useMessages(id: string) {
  return useQuery({
    queryKey: messagesKey(id),
    queryFn: () => api<Message[]>(`conversations/${id}/messages`),
  });
}

export function useAvailableModels() {
  return useQuery({
    queryKey: ["models"],
    queryFn: () => api<AvailableModel[]>("models"),
    refetchInterval: 30_000,
  });
}

/** Put changed messages and a changed conversation into the cache. */
function useStore() {
  const client = useQueryClient();
  return {
    messages(id: string, changed: Message[]) {
      client.setQueryData<Message[]>(messagesKey(id), (old = []) => [
        ...old.map((m) => changed.find((c) => c.id === m.id) ?? m),
        ...changed.filter((c) => !old.some((m) => m.id === c.id)),
      ]);
    },
    conversation(conversation: Conversation) {
      client.setQueryData(conversationKey(conversation.id), conversation);
      client.invalidateQueries({ queryKey: ["conversations"] });
    },
    current(id: string, messageId: string) {
      client.setQueryData<Conversation>(
        conversationKey(id),
        (old) => old && { ...old, current_message: messageId },
      );
    },
  };
}

export function useStoreMessage(conversationId: string) {
  const store = useStore();
  return (message: Message) => store.messages(conversationId, [message]);
}

interface AskInput extends AnswerOptions {
  content: string;
  parent: string | null;
  sources: Sources | null;
  mode: AnswerMode;
  agent?: string | null;
  skill?: string | null;
  /** Leave out to start a new conversation. */
  conversationId?: string;
  isTemporary?: boolean;
  project?: string;
}

export function useAsk() {
  const store = useStore();
  return useMutation({
    mutationFn: async ({ conversationId, isTemporary, project, ...body }: AskInput) => {
      const id =
        conversationId ??
        (await api<Conversation>("conversations", "POST", { is_temporary: isTemporary, project })).id;
      return api<Schema["AskResult"]>(`conversations/${id}/messages`, "POST", body);
    },
    onSuccess: ({ question, answer, conversation }) => {
      store.messages(conversation.id, [question, answer]);
      store.conversation(conversation);
    },
  });
}

export function useRegenerate(conversationId: string) {
  const store = useStore();
  return useMutation({
    mutationFn: ({ messageId, ...options }: AnswerOptions & { messageId: string }) =>
      api<Message>(`messages/${messageId}/regenerate`, "POST", options),
    onSuccess: (answer) => {
      store.messages(conversationId, [answer]);
      store.current(conversationId, answer.id);
    },
  });
}

export function useStop() {
  return useMutation({ mutationFn: (messageId: string) => api(`messages/${messageId}/stop`, "POST") });
}

export function useUpdateConversation() {
  const store = useStore();
  return useMutation({
    mutationFn: ({ id, ...change }: { id: string } & Schema["PatchedConversationRequest"]) =>
      api<Conversation>(`conversations/${id}`, "PATCH", change),
    onSuccess: store.conversation,
  });
}

export function useDeleteConversation() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api(`conversations/${id}`, "DELETE"),
    onSuccess: (_, id) => {
      client.removeQueries({ queryKey: conversationKey(id) });
      client.removeQueries({ queryKey: messagesKey(id) });
      return client.invalidateQueries({ queryKey: ["conversations"] });
    },
  });
}

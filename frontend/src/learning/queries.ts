import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, type Schema } from "@/api/client";

export interface LearningSource {
  document?: string;
  chunk?: string;
  title?: string;
  heading?: string;
  page?: number | null;
  quote?: string;
  is_weak?: boolean;
  is_hidden?: boolean;
}

export interface Card {
  id: string;
  front: string;
  back: string;
  source?: LearningSource;
}

export type Difficulty = "easy" | "medium" | "hard";

export interface Question {
  id: string;
  text: string;
  options: string[];
  answer: number;
  explanation: string;
  difficulty: Difficulty;
  source?: LearningSource;
}

export type Overview = Schema["LearningOverview"];
export type CardProgress = Schema["CardProgress"];
export type Attempt = Schema["Attempt"];
export type Grade = Schema["GradeEnum"];

export const newId = () => crypto.randomUUID().replaceAll("-", "").slice(0, 12);

export const useOverview = () =>
  useQuery({
    queryKey: ["learning", "overview"],
    queryFn: () => api<Overview>(`learning/overview?offset=${-new Date().getTimezoneOffset()}`),
  });

export const useDeckProgress = (deck: string) =>
  useQuery({ queryKey: ["learning", "deck", deck], queryFn: () => api<CardProgress[]>(`learning/decks/${deck}/reviews`), staleTime: 0 });

export function useReview(deck: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { card: string; grade: Grade }) => api<CardProgress>(`learning/decks/${deck}/reviews`, "POST", body),
    onSuccess: () => client.invalidateQueries({ queryKey: ["learning", "overview"] }),
  });
}

export const useAttempts = (quiz: string) =>
  useQuery({ queryKey: ["learning", "quiz", quiz], queryFn: () => api<Attempt[]>(`learning/quizzes/${quiz}/attempts`) });

export function useAttempt(quiz: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (answers: { question: string; choice: number | null }[]) => api<Attempt>(`learning/quizzes/${quiz}/attempts`, "POST", { answers }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["learning"] }),
  });
}

/** The cards to learn now: first what is due, longest waiting first, and then new ones. */
export function queueOf(cards: Card[], progress: CardProgress[], now: number, mostNew: number): Card[] {
  const known = new Map(progress.map((one) => [one.card, one]));
  const at = (card: Card) => new Date(known.get(card.id)!.due_at).getTime();
  const due = cards.filter((card) => known.has(card.id) && at(card) <= now).toSorted((a, b) => at(a) - at(b));
  return [...due, ...cards.filter((card) => !known.has(card.id)).slice(0, mostNew)];
}

/** Some of the questions in a random order. `random` gives numbers from 0 up to 1. */
export function drawQuestions(questions: Question[], level: Difficulty | "", count: number, random = Math.random): Question[] {
  const left = questions.filter((one) => !level || one.difficulty === level);
  for (let index = left.length - 1; index > 0; index -= 1) {
    const other = Math.floor(random() * (index + 1));
    [left[index], left[other]] = [left[other]!, left[index]!];
  }
  return left.slice(0, count);
}

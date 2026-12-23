import {
  AppWindow,
  ChartColumn,
  FileText,
  GalleryVerticalEnd,
  ListChecks,
  type LucideIcon,
  PenTool,
  Presentation,
  Sheet,
} from "lucide-react";

import type { Kind } from "./queries";

interface About {
  label: string;
  plural: string;
  Icon: LucideIcon;
  /** What the server can turn it into. */
  formats: { value: string; label: string }[];
  /** What to write in the box for a request. */
  example: string;
}

const PDF = { value: "pdf", label: "PDF" };
const WORD = { value: "docx", label: "Word (.docx)" };
const EXCEL = { value: "xlsx", label: "Excel (.xlsx)" };

export const KINDS: Record<Kind, About> = {
  document: {
    label: "Document",
    plural: "Documents",
    Icon: FileText,
    formats: [WORD, PDF, { value: "md", label: "Markdown (.md)" }, { value: "txt", label: "Text (.txt)" }],
    example: "A proposal for replacing the pumps in building 4, for the management board",
  },
  slides: {
    label: "Presentation",
    plural: "Presentations",
    Icon: Presentation,
    formats: [{ value: "pptx", label: "PowerPoint (.pptx)" }, PDF],
    example: "An introduction to our safety rules for new colleagues",
  },
  sheet: {
    label: "Spreadsheet",
    plural: "Spreadsheets",
    Icon: Sheet,
    formats: [EXCEL, { value: "csv", label: "CSV, first sheet" }, PDF],
    example: "A budget for a two day workshop with 30 people, with a total for each category",
  },
  whiteboard: {
    label: "Whiteboard",
    plural: "Whiteboards",
    Icon: PenTool,
    formats: [],
    example: "How a purchase request is approved, from the employee to the finance department",
  },
  dashboard: {
    label: "Dashboard",
    plural: "Dashboards",
    Icon: ChartColumn,
    formats: [EXCEL, PDF],
    example: "Costs for each month and department, with the total",
  },
  app: {
    label: "App",
    plural: "Apps",
    Icon: AppWindow,
    formats: [],
    example: "A calculator that converts between units of pressure",
  },
  cards: {
    label: "Flashcards",
    plural: "Flashcards",
    Icon: GalleryVerticalEnd,
    formats: [WORD, PDF, { value: "csv", label: "CSV" }],
    example: "The main terms of the travel policy",
  },
  quiz: {
    label: "Quiz",
    plural: "Quizzes",
    Icon: ListChecks,
    formats: [WORD, PDF],
    example: "The rules for working at height",
  },
};

export const STUDIO_KINDS: Kind[] = ["document", "slides", "sheet", "whiteboard", "dashboard", "app"];
export const LEARNING_KINDS: Kind[] = ["cards", "quiz"];

export const IMPORT_ACCEPT = ".docx,.doc,.odt,.md,.txt,.pdf,.pptx,.ppt,.odp,.xlsx,.xls,.ods,.csv,.tsv,.excalidraw";

export const DIAGRAMS = [
  ["flowchart", "Flowchart"],
  ["mindmap", "Mind map"],
  ["process", "Process"],
  ["architecture", "Architecture"],
  ["organization", "Organization chart"],
] as const;

export const LEVELS = [
  ["", "Mixed"],
  ["easy", "Easy"],
  ["medium", "Medium"],
  ["hard", "Hard"],
] as const;

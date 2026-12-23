import "@excalidraw/excalidraw/index.css";
import "./whiteboard.css";

import { convertToExcalidrawElements, Excalidraw, exportToBlob, exportToCanvas, exportToSvg, getCommonBounds, hashElementsVersion, MainMenu, serializeAsJSON } from "@excalidraw/excalidraw";
import type { ExcalidrawElement, NonDeletedExcalidrawElement } from "@excalidraw/excalidraw/element/types";
import type { BinaryFiles, ExcalidrawImperativeAPI } from "@excalidraw/excalidraw/types";
import { FileJson, FileText, Image as ImageIcon, Shapes, Sparkles } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { useCan } from "@/auth/session";
import { Button } from "@/ui/Button";
import { useDark } from "@/ui/useDark";

import type { EditorProps } from "../editor";
import { pictureToPdf } from "../pdf";
import { downloadBlob, fileName } from "../queries";
import { type Diagram, draw, PLAIN_FONT } from "./diagram";
import { WhiteboardAssistant } from "./WhiteboardAssistant";

declare global {
  interface Window {
    EXCALIDRAW_ASSET_PATH?: string;
  }
}
window.EXCALIDRAW_ASSET_PATH = "/whiteboard/";

export interface WhiteboardContent {
  elements?: ExcalidrawElement[];
  files?: BinaryFiles;
  /** What the AI model planned. It gets its shapes when the board is opened for the first time. */
  diagram?: Diagram;
}

const PADDING = 24;
const LARGEST = 8000;
/** The tools lie over the board, so what is shown gets some room around it. */
const FIT = { fitToViewport: true, viewportZoomFactor: 0.75, maxZoom: 1 } as const;

export default function WhiteboardEditor({ artifact, content, canEdit, onChange, onDownloads }: EditorProps<WhiteboardContent>) {
  const [board, setBoard] = useState<ExcalidrawImperativeAPI | null>(null);
  const [ai, setAi] = useState(false);
  const canUse = useCan()("artifacts.use");
  const dark = useDark();
  const version = useRef<number | null>(null);
  /** Whether the board was made to fit into the window. That is done once, on opening. */
  const shown = useRef(false);
  const tell = useRef(onChange);
  tell.current = onChange;
  const title = useRef(artifact.title);

  useEffect(() => {
    if (!board) return;
    let stop = false;
    if (content.diagram) {
      const { diagram } = content;
      void fontReady().then(() => {
        if (stop) return;
        board.updateScene({ elements: convertToExcalidrawElements(draw(diagram)), captureUpdate: "NEVER" });
        board.scrollToContent(undefined, FIT);
        // From now on the shapes are what counts, and the plan is no longer needed.
        if (canEdit) tell.current(() => read(board));
      });
    }
    onDownloads([
      { label: "PNG picture", Icon: ImageIcon, run: async () => downloadBlob(await exportToBlob(await picture(board)), fileName(title.current, "png")) },
      { label: "SVG drawing", Icon: Shapes, run: async () => downloadBlob(await toSvg(board), fileName(title.current, "svg")) },
      { label: "PDF", Icon: FileText, run: async () => downloadBlob(await toPdf(board), fileName(title.current, "pdf")) },
      {
        label: "Whiteboard file (.excalidraw)",
        Icon: FileJson,
        run: () => {
          const text = serializeAsJSON(board.getSceneElements(), board.getAppState(), board.getFiles(), "local");
          downloadBlob(new Blob([text], { type: "application/json" }), fileName(title.current, "excalidraw"));
        },
      },
    ]);
    return () => {
      stop = true;
      onDownloads([]);
    };
  }, [board, canEdit, content, onDownloads]);

  const changed = (now: readonly ExcalidrawElement[]) => {
    if (board && now.length && !shown.current) board.scrollToContent(undefined, FIT);
    if (board) shown.current = true;
    const next = hashElementsVersion(now);
    const before = version.current;
    version.current = next;
    // It also tells about every move of the pointer, and once at the beginning.
    if (before === null || before === next || !canEdit || !board) return;
    onChange(() => read(board));
  };
  const insert = (diagram: Diagram, replace: boolean) => {
    if (!board) return;
    const old = replace ? [] : board.getSceneElements();
    const [, top, right] = old.length ? getCommonBounds(old) : [0, 0, -120];
    const made = convertToExcalidrawElements(draw(diagram, { x: right + 120, y: top }));
    board.updateScene({ elements: [...old, ...made], captureUpdate: "IMMEDIATELY" });
    board.scrollToContent(made, FIT);
  };
  return (
    <div className="relative flex h-full">
      <div className="whiteboard relative min-w-0 flex-1">
        <Excalidraw
          excalidrawAPI={setBoard}
          initialData={{
            elements: content.elements ?? [],
            files: content.files ?? {},
            appState: { currentItemRoughness: 0, currentItemFontFamily: PLAIN_FONT, currentItemStrokeWidth: 2 },
            scrollToContent: true,
          }}
          autoFocus
          onChange={changed}
          theme={dark ? "dark" : "light"}
          viewModeEnabled={!canEdit}
          aiEnabled={false}
          validateEmbeddable={false}
          name={artifact.title}
          UIOptions={{ canvasActions: { loadScene: false, saveToActiveFile: false, toggleTheme: false, export: false, saveAsImage: false } }}
          renderTopRightUI={() =>
            canEdit && canUse ? (
              <Button size="sm" aria-pressed={ai} onClick={() => setAi(!ai)}>
                <Sparkles className="text-accent size-4" aria-hidden />
                <span className="max-md:sr-only">AI help</span>
              </Button>
            ) : null
          }
        >
          <MainMenu>
            {canEdit && <MainMenu.DefaultItems.ClearCanvas />}
            <MainMenu.DefaultItems.SearchMenu />
            <MainMenu.DefaultItems.Help />
            <MainMenu.Separator />
            <MainMenu.DefaultItems.ChangeCanvasBackground />
          </MainMenu>
        </Excalidraw>
      </div>
      {ai && canEdit && (
        <WhiteboardAssistant artifact={artifact} isEmpty={!board?.getSceneElements().length} onInsert={insert} onClose={() => setAi(false)} />
      )}
    </div>
  );
}

/** Shapes get the size of their text when they are made, so its font has to be there before. */
async function fontReady() {
  for (let tries = 0; tries < 40; tries += 1) {
    // The library makes its fonts known a moment after it starts.
    if ((await document.fonts.load("20px Nunito")).length) return;
    await new Promise((done) => setTimeout(done, 50));
  }
}

function read(board: ExcalidrawImperativeAPI): WhiteboardContent {
  const elements = board.getSceneElements();
  // Pictures that were deleted from the board stay in its memory, and need no place in the file.
  const used = new Set(elements.map((one) => (one.type === "image" ? one.fileId : null)));
  const files = Object.fromEntries(Object.entries(board.getFiles()).filter(([id]) => used.has(id as never)));
  return { elements: [...elements], files };
}

async function picture(board: ExcalidrawImperativeAPI) {
  const elements = board.getSceneElements();
  if (!elements.length) throw new Error("The whiteboard is empty.");
  const files = board.getFiles();
  const appState = { exportBackground: true, viewBackgroundColor: "#ffffff", exportWithDarkMode: false };
  const [left, top, right, bottom] = getCommonBounds(elements);
  // A browser cannot make a picture of any size.
  const scale = Math.min(2, LARGEST / Math.max(right - left + PADDING * 2, bottom - top + PADDING * 2));
  const getDimensions = (width: number, height: number) => ({ width: width * scale, height: height * scale, scale });
  return { elements: elements as NonDeletedExcalidrawElement[], files, appState, exportPadding: PADDING, getDimensions, scale };
}

async function toSvg(board: ExcalidrawImperativeAPI): Promise<Blob> {
  const { elements, files, appState, exportPadding } = await picture(board);
  const svg = await exportToSvg({ elements, files, appState, exportPadding });
  return new Blob([new XMLSerializer().serializeToString(svg)], { type: "image/svg+xml" });
}

async function toPdf(board: ExcalidrawImperativeAPI): Promise<Blob> {
  const about = await picture(board);
  const canvas = await exportToCanvas(about);
  const jpeg = await new Promise<Blob | null>((done) => canvas.toBlob(done, "image/jpeg", 0.94));
  if (!jpeg) throw new Error("The picture could not be made.");
  const { width, height } = canvas;
  const points = (pixels: number) => Math.round((pixels / about.scale) * 0.75);
  return pictureToPdf(jpeg, { width, height }, points(width), points(height));
}

import { type CSSProperties, type ReactNode, useEffect, useRef, useState } from "react";

import { type ChartLook, ChartView } from "@/charts/ChartView";

import { assetUrl } from "../queries";
import { colorOf, HEIGHT, type Slide, type SlideElement, type Theme, WIDTH } from "./model";

interface Props {
  slide: Slide;
  theme: Theme;
  artifact: string;
  scale: number;
  /** The one that is being typed in is drawn by the editor. */
  hidden?: string | null;
  /** Shows where something can be filled in. */
  isEditing?: boolean;
  children?: ReactNode;
}

/** A slide as it will be in the file. */
export function SlideView({ slide, theme, artifact, scale, hidden, isEditing, children }: Props) {
  return (
    <div className="relative shrink-0 overflow-hidden" style={{ width: WIDTH * scale, height: HEIGHT * scale }}>
      <div
        className="absolute top-0 left-0 origin-top-left"
        style={{
          width: WIDTH,
          height: HEIGHT,
          transform: `scale(${scale})`,
          background: colorOf(theme, slide.background, "background"),
          fontFamily: fontOf(theme),
        }}
      >
        {slide.elements.map((element) => (
          <div key={element.id} style={{ ...boxOf(element), visibility: element.id === hidden ? "hidden" : undefined }}>
            <Drawn element={element} theme={theme} artifact={artifact} isEditing={isEditing} />
          </div>
        ))}
        {children}
      </div>
    </div>
  );
}

// Fonts of the same width stand in where the computer does not have those of Office.
const SIMILAR: Record<string, string> = { Calibri: "Carlito", Cambria: "Caladea", Arial: "Liberation Sans" };
export const fontOf = ({ font }: Theme) => `"${font}", "${SIMILAR[font] ?? font}", ${font === "Cambria" ? "serif" : "sans-serif"}`;

export const boxOf = ({ x, y, w, h }: SlideElement): CSSProperties => ({ position: "absolute", left: x, top: y, width: w, height: h });

export function textStyle(element: SlideElement, theme: Theme): CSSProperties {
  return {
    fontSize: element.size ?? 24,
    fontWeight: element.bold ? 700 : 400,
    fontStyle: element.italic ? "italic" : undefined,
    textAlign: element.align ?? (element.type === "shape" ? "center" : "left"),
    color: colorOf(theme, element.color, element.type === "shape" ? "onAccent" : "text"),
    lineHeight: 1.2,
    padding: 8,
    whiteSpace: "pre-wrap",
    overflowWrap: "break-word",
  };
}

export function lookOf(theme: Theme, size = 16): ChartLook {
  return { colors: theme.series, ink: theme.text, muted: theme.muted, grid: `${theme.muted}44`, background: theme.background, font: fontOf(theme), size };
}

const JUSTIFY = { top: "flex-start", middle: "center", bottom: "flex-end" };

function Words({ element, theme }: { element: SlideElement; theme: Theme }) {
  const size = element.size ?? 24;
  return (
    <div
      className="flex size-full flex-col"
      style={{
        ...textStyle(element, theme),
        justifyContent: JUSTIFY[element.valign ?? (element.type === "shape" ? "middle" : "top")],
        background: element.type === "text" && element.fill ? colorOf(theme, element.fill, "surface") : undefined,
      }}
    >
      {(element.text ?? "").split("\n").map((line, index) => {
        const words = line.replace(/^\t+/, "");
        const level = Math.min(4, line.length - words.length);
        const hasBullet = !!element.bullets && !!words;
        return (
          <p
            key={index}
            style={{ fontSize: size * 0.88 ** level, paddingLeft: size * (level + (hasBullet ? 1 : 0)), minHeight: "1.2em", position: "relative" }}
          >
            {hasBullet && (
              <span aria-hidden style={{ position: "absolute", left: size * level, fontFamily: "Arial, sans-serif" }}>
                •
              </span>
            )}
            {words}
          </p>
        );
      })}
    </div>
  );
}

const HINTS: Record<string, string> = { title: "Title", body: "Text", second: "Text", image: "Picture" };

function Drawn({ element, theme, artifact, isEditing }: { element: SlideElement; theme: Theme; artifact: string; isEditing?: boolean }) {
  const { type } = element;
  if (type === "text") {
    if (!element.text && isEditing) {
      return (
        <div className="size-full border-2 border-dashed" style={{ ...textStyle(element, theme), borderColor: `${theme.muted}66`, opacity: 0.6 }}>
          {HINTS[element.slot ?? ""] ?? "Text"}
        </div>
      );
    }
    return <Words element={element} theme={theme} />;
  }
  if (type === "image") {
    if (element.asset) {
      return <img src={assetUrl(artifact, element.asset)} alt={element.alt ?? ""} draggable={false} className="size-full object-contain" />;
    }
    return isEditing ? (
      <div className="flex size-full items-center justify-center border-2 border-dashed text-2xl" style={{ color: theme.muted, borderColor: `${theme.muted}66` }}>
        Picture
      </div>
    ) : null;
  }
  if (type === "chart") return element.chart ? <ChartView data={element.chart} look={lookOf(theme)} still /> : null;
  if (type === "table") return <Table element={element} theme={theme} />;
  return <Shape element={element} theme={theme} />;
}

function Table({ element, theme }: { element: SlideElement; theme: Theme }) {
  const rows = element.rows ?? [];
  const hasHeader = element.header !== false;
  return (
    <table className="size-full table-fixed border-collapse" style={{ fontSize: element.size ?? 18, lineHeight: 1.2 }}>
      <tbody>
        {rows.map((row, index) => {
          const isHeader = hasHeader && index === 0;
          return (
            <tr key={index} style={{ background: isHeader ? theme.accent : index % 2 ? theme.surface : theme.background }}>
              {row.map((cell, column) => (
                <td
                  key={column}
                  className="wrap-break-word"
                  style={{ padding: 8, border: `1px solid ${theme.background}`, color: isHeader ? theme.onAccent : theme.text, fontWeight: isHeader ? 700 : 400 }}
                >
                  {cell}
                </td>
              ))}
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

function Shape({ element, theme }: { element: SlideElement; theme: Theme }) {
  const { shape, w, h } = element;
  const color = colorOf(theme, element.fill, "accent");
  const stroke = element.stroke ? colorOf(theme, element.stroke, "accent") : "none";
  if (shape === "line") {
    return (
      <svg className="size-full overflow-visible">
        <line x1={0} y1={0} x2={w} y2={h} stroke={colorOf(theme, element.stroke ?? element.fill, "accent")} strokeWidth={2.7} />
      </svg>
    );
  }
  // As PowerPoint draws them without a change to their handles.
  const head = Math.min(w, h / 2);
  const round = Math.min(w, h) * 0.1667;
  return (
    <>
      <svg className="absolute inset-0 size-full overflow-visible" fill={color} stroke={stroke} strokeWidth={stroke === "none" ? 0 : 1}>
        {shape === "ellipse" ? (
          <ellipse cx={w / 2} cy={h / 2} rx={w / 2} ry={h / 2} />
        ) : shape === "arrow" ? (
          <polygon points={`0,${h / 4} ${w - head},${h / 4} ${w - head},0 ${w},${h / 2} ${w - head},${h} ${w - head},${(h * 3) / 4} 0,${(h * 3) / 4}`} />
        ) : (
          <rect width={w} height={h} rx={shape === "roundRect" ? round : 0} />
        )}
      </svg>
      <div className="relative size-full">{element.text && <Words element={element} theme={theme} />}</div>
    </>
  );
}

/** How large a slide can be in the space there is. */
export function useScale(padding = 0) {
  const box = useRef<HTMLDivElement>(null);
  const [scale, setScale] = useState(0.5);
  useEffect(() => {
    const element = box.current!;
    const measure = () => {
      const wide = (element.clientWidth - padding * 2) / WIDTH;
      const high = (element.clientHeight - padding * 2) / HEIGHT;
      setScale(Math.max(0.1, Math.min(wide, high)));
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, [padding]);
  return { box, scale };
}

import {
  ArcElement,
  BarController,
  BarElement,
  CategoryScale,
  Chart,
  type ChartConfiguration,
  DoughnutController,
  Filler,
  Legend,
  LinearScale,
  LineController,
  LineElement,
  PieController,
  PointElement,
  Title,
  Tooltip,
} from "chart.js";
import { useEffect, useRef } from "react";

Chart.register(
  ArcElement,
  BarController,
  BarElement,
  CategoryScale,
  DoughnutController,
  Filler,
  Legend,
  LinearScale,
  LineController,
  LineElement,
  PieController,
  PointElement,
  Title,
  Tooltip,
);

export const CHART_TYPES = [
  ["bar", "Columns"],
  ["horizontal", "Bars"],
  ["stacked", "Stacked columns"],
  ["line", "Lines"],
  ["area", "Areas"],
  ["pie", "Pie"],
  ["doughnut", "Ring"],
] as const;
export type ChartType = (typeof CHART_TYPES)[number][0];

export interface ChartData {
  type: ChartType;
  title?: string;
  categories: string[];
  series: { name: string; values: (number | null)[] }[];
}

export interface ChartLook {
  colors: string[];
  ink: string;
  muted: string;
  grid: string;
  background: string;
  font?: string;
  size?: number;
}

export const isRound = (type: string) => type === "pie" || type === "doughnut";

interface Props {
  data: ChartData;
  look: ChartLook;
  /** A picture without a tooltip, for a slide. */
  still?: boolean;
  onPick?: (category: string) => void;
}

const number = new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 });

export function ChartView({ data, look, still = false, onPick }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const pick = useRef(onPick);
  pick.current = onPick;
  // Comparing the text keeps the chart in place while something else on the page changes.
  const about = JSON.stringify([data, look, still]);
  useEffect(() => {
    const [now, colors, isStill] = JSON.parse(about) as [ChartData, ChartLook, boolean];
    const chart = new Chart(canvas.current!, configure(now, colors, isStill, (category) => pick.current?.(category)));
    return () => chart.destroy();
  }, [about]);
  const names = data.series.map((one) => one.name).filter(Boolean).join(", ");
  return (
    <div className="relative size-full">
      <canvas ref={canvas} role="img" aria-label={`Chart: ${data.title || names || "no name"}`} />
    </div>
  );
}

function configure(
  { type, title, categories, series }: ChartData,
  look: ChartLook,
  still: boolean,
  onPick: (category: string) => void,
): ChartConfiguration {
  const round = isRound(type);
  const filled = type === "area";
  const lines = type === "line" || filled;
  const size = look.size ?? 12;
  const font = { family: look.font ?? '"Inter Variable", sans-serif', size };
  const color = (index: number) => look.colors[index % look.colors.length]!;
  const stacked = type === "stacked" || filled;
  const values = {
    stacked,
    beginAtZero: !lines || filled,
    border: { display: false },
    grid: { color: look.grid, drawTicks: false },
    ticks: { color: look.muted, font, padding: 6, maxTicksLimit: 7 },
  };
  const names = {
    stacked,
    border: { color: look.grid },
    grid: { display: false },
    ticks: { color: look.muted, font, maxRotation: 40, autoSkipPadding: 8 },
  };
  return {
    type: round ? (type as "pie" | "doughnut") : lines ? "line" : "bar",
    data: {
      labels: categories,
      datasets: series.slice(0, round ? 1 : undefined).map((one, index) => ({
        label: one.name,
        data: one.values,
        backgroundColor: round ? categories.map((_, n) => color(n)) : filled ? `${color(index)}55` : color(index),
        borderColor: round || type === "stacked" ? look.background : color(index),
        borderWidth: round ? 2 : lines ? 2 : type === "stacked" ? 1 : 0,
        ...(lines && { fill: filled ? "stack" : false, pointRadius: categories.length > 40 ? 0 : 3, pointBackgroundColor: color(index), tension: 0 }),
        ...(!lines && !round && { borderRadius: 3, maxBarThickness: 56, categoryPercentage: 0.75 }),
      })),
    },
    options: {
      animation: false,
      responsive: true,
      maintainAspectRatio: false,
      devicePixelRatio: Math.max(2, window.devicePixelRatio),
      indexAxis: type === "horizontal" ? "y" : "x",
      events: still ? [] : ["mousemove", "mouseout", "click", "touchstart"],
      interaction: { mode: round ? "nearest" : "index", intersect: round, axis: type === "horizontal" ? "y" : "x" },
      onClick: (_event, elements) => {
        const place = elements[0]?.index;
        if (place !== undefined) onPick(categories[place]!);
      },
      scales: round ? {} : type === "horizontal" ? { x: values, y: names } : { x: names, y: values },
      plugins: {
        legend: {
          display: round || series.length > 1,
          position: "bottom",
          labels: { color: look.ink, font, boxWidth: size, boxHeight: size, padding: size },
        },
        title: { display: !!title, text: title, color: look.ink, font: { ...font, size: size * 1.15, weight: 600 }, padding: { bottom: size } },
        tooltip: {
          enabled: !still,
          callbacks: {
            label: ({ dataset, raw, label }) => ` ${round ? label : dataset.label || "Value"}: ${raw === null ? "none" : number.format(Number(raw))}`,
          },
        },
      },
    },
  } as ChartConfiguration;
}

/** Colours that stay apart for people with colour blindness, for each theme of the app. */
export const APP_LOOK: Record<"light" | "dark", ChartLook> = {
  light: {
    colors: ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"],
    ink: "#152021",
    muted: "#586768",
    grid: "#dde3e3",
    background: "#ffffff",
  },
  dark: {
    colors: ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"],
    ink: "#e6ecec",
    muted: "#9aa9aa",
    grid: "#2c3637",
    background: "#1c2324",
  },
};

"use client";

import { useEffect, useRef } from "react";
import type { Config, Data, Layout } from "plotly.js";

type PlotlyLib = {
  react: (el: HTMLElement, data: Data[], layout: Partial<Layout>, config: Partial<Config>) => Promise<unknown>;
  purge: (el: HTMLElement) => void;
  Plots: { resize: (el: HTMLElement) => void };
};

let plotlyPromise: Promise<PlotlyLib> | null = null;
function loadPlotly(): Promise<PlotlyLib> {
  // Carga diferida: Plotly pesa ~3 MB; solo se descarga en paginas con graficos.
  plotlyPromise ??= import("plotly.js-dist-min").then((m) => (m.default ?? m) as unknown as PlotlyLib);
  return plotlyPromise;
}

export const COLORS = {
  up: "#2fd4a7", down: "#ff6b81", accent: "#6d8cff", warn: "#f5b84b", info: "#5cc8ff", muted: "#8b98a8",
  series: ["#6d8cff", "#2fd4a7", "#f5b84b", "#ff6b81", "#5cc8ff", "#c084fc", "#f472b6", "#a3e635", "#fb923c", "#94a3b8"],
};

export const baseLayout: Partial<Layout> = {
  paper_bgcolor: "rgba(0,0,0,0)",
  plot_bgcolor: "rgba(0,0,0,0)",
  font: { color: "#c9d4df", family: "var(--font-geist-sans), system-ui", size: 12 },
  margin: { l: 56, r: 18, t: 28, b: 40 },
  xaxis: { gridcolor: "#1f2833", zerolinecolor: "#2b3744", linecolor: "#2b3744" },
  yaxis: { gridcolor: "#1f2833", zerolinecolor: "#2b3744", linecolor: "#2b3744" },
  legend: { orientation: "h", y: 1.08, x: 0, bgcolor: "rgba(0,0,0,0)" },
  hoverlabel: { bgcolor: "#151b24", bordercolor: "#2b3744", font: { color: "#e6edf3" } },
  hovermode: "x unified",
};

export default function Plot({ data, layout, height = 360, className = "" }: {
  data: Data[]; layout?: Partial<Layout>; height?: number; className?: string;
}) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let alive = true;
    const el = ref.current;
    if (!el) return;
    loadPlotly().then((P) => {
      if (!alive || !el) return;
      const merged: Partial<Layout> = {
        ...baseLayout, ...layout, height,
        xaxis: { ...baseLayout.xaxis, ...(layout?.xaxis ?? {}) },
        yaxis: { ...baseLayout.yaxis, ...(layout?.yaxis ?? {}) },
      };
      P.react(el, data, merged, { responsive: true, displaylogo: false, modeBarButtonsToRemove: ["lasso2d", "select2d"] });
    });
    return () => { alive = false; };
  }, [data, layout, height]);

  useEffect(() => {
    const el = ref.current;
    return () => { if (el && plotlyPromise) plotlyPromise.then((P) => P.purge(el)); };
  }, []);

  return <div ref={ref} className={`w-full ${className}`} style={{ minHeight: height }} />;
}

import { BarChart, CustomChart, LineChart } from "echarts/charts";
import { DataZoomComponent, GridComponent, MarkLineComponent, TooltipComponent, LegendComponent } from "echarts/components";
import * as echarts from "echarts/core";
import { LegacyGridContainLabel } from "echarts/features";
import { CanvasRenderer } from "echarts/renderers";
import { useEffect, useRef } from "react";
import type { EChartsCoreOption } from "echarts/core";

echarts.use([LegacyGridContainLabel, LineChart, BarChart, CustomChart, GridComponent, TooltipComponent, DataZoomComponent, MarkLineComponent, LegendComponent, CanvasRenderer]);

const isDark = () => document.documentElement.classList.contains("dark");

/** Dünner ECharts-Wrapper: passt sich Grösse und Farbschema an. */
/** `onColor`: Diagramm liegt auf einem Farbfeld (weisse Schrift und Linien). */
export function Chart({ option, height = 220, ariaLabel, onColor = false }: { option: EChartsCoreOption; height?: number; ariaLabel: string; onColor?: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  const chart = useRef<echarts.ECharts | null>(null);

  useEffect(() => {
    if (!ref.current) return;
    const make = () => {
      chart.current?.dispose();
      chart.current = echarts.init(ref.current!, undefined, { renderer: "canvas" });
      chart.current.setOption(withTheme(option, onColor));
    };
    make();
    const ro = new ResizeObserver(() => chart.current?.resize());
    ro.observe(ref.current);
    const mo = new MutationObserver(make); // Hell/Dunkel-Wechsel
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
    return () => { ro.disconnect(); mo.disconnect(); chart.current?.dispose(); chart.current = null; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => { chart.current?.setOption(withTheme(option, onColor), true); }, [option, onColor]);

  return <div ref={ref} role="img" aria-label={ariaLabel} style={{ height, width: "100%" }} />;
}

/** Kategorische Reihenfolge der geprüften Palette (hell/dunkel), siehe dataviz-Palette. */
export const SERIES_LIGHT = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#4a3aa7", "#e34948"];
export const SERIES_DARK = ["#3987e5", "#d95926", "#199e70", "#c98500", "#d55181", "#008300", "#9085e9", "#e66767"];
export const seriesColors = () => (isDark() ? SERIES_DARK : SERIES_LIGHT);

export function withTheme(option: EChartsCoreOption, onColor = false): EChartsCoreOption {
  const dark = isDark();
  const text = onColor ? "rgba(255,255,255,0.88)" : dark ? "#a1a7b5" : "#535a69";
  const line = onColor ? "rgba(255,255,255,0.22)" : dark ? "#272a33" : "#e3e6ec";
  const panel = dark ? "#1d2025" : "#ffffff";
  const edge = dark ? "#3a3f4a" : "#c9ced8";
  const o = option as Record<string, unknown>;
  return {
    backgroundColor: "transparent",
    textStyle: { color: text, fontSize: 11, fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif" },
    color: seriesColors(),
    grid: { left: 4, right: 10, top: 14, bottom: 4, containLabel: true },
    ...o,
    tooltip: {
      trigger: "axis", confine: true, backgroundColor: panel, borderColor: edge, borderWidth: 1, padding: [6, 10],
      textStyle: { color: dark ? "#d4d7e0" : "#1f2430", fontSize: 12 },
      axisPointer: { type: "line", lineStyle: { color: edge, width: 1 } },
      extraCssText: "box-shadow:0 4px 14px rgba(0,0,0,.28);border-radius:6px;",
      ...((o.tooltip as object | undefined) ?? {}),
    },
    xAxis: withDefaults(o.xAxis, { axisLine: { lineStyle: { color: line } }, axisTick: { show: false }, axisLabel: { color: text, fontSize: 11 }, splitLine: { show: false } }),
    yAxis: withDefaults(o.yAxis, { axisLine: { show: false }, axisTick: { show: false }, splitLine: { lineStyle: { color: line } }, axisLabel: { color: text, fontSize: 11 } }),
  };
}

/** Achsen dürfen ein Objekt oder ein Array (mehrere Achsen) sein; Standardfarben gelten für jede. */
function withDefaults(axis: unknown, defaults: object): object | object[] {
  const merge = (a: Record<string, unknown>) => {
    const d = defaults as Record<string, unknown>;
    // Verschachtelte Stile (axisLabel, axisLine …) ergänzen sich, damit eine Teilangabe die Farbe nicht verliert.
    const out: Record<string, unknown> = { ...d, ...a };
    for (const k of Object.keys(d)) if (d[k] && typeof d[k] === "object" && a[k] && typeof a[k] === "object") out[k] = { ...(d[k] as object), ...(a[k] as object) };
    return out;
  };
  return Array.isArray(axis) ? axis.map((a) => merge(a as Record<string, unknown>)) : merge((axis as Record<string, unknown>) ?? {});
}

import { BarChart, LineChart } from "echarts/charts";
import { DataZoomComponent, GridComponent, MarkLineComponent, TooltipComponent, LegendComponent } from "echarts/components";
import * as echarts from "echarts/core";
import { LegacyGridContainLabel } from "echarts/features";
import { CanvasRenderer } from "echarts/renderers";
import { useEffect, useRef } from "react";
import type { EChartsCoreOption } from "echarts/core";

echarts.use([LegacyGridContainLabel, LineChart, BarChart, GridComponent, TooltipComponent, DataZoomComponent, MarkLineComponent, LegendComponent, CanvasRenderer]);

const isDark = () => document.documentElement.classList.contains("dark");

/** Dünner ECharts-Wrapper: passt sich Grösse und Farbschema an. */
export function Chart({ option, height = 220, ariaLabel }: { option: EChartsCoreOption; height?: number; ariaLabel: string }) {
  const ref = useRef<HTMLDivElement>(null);
  const chart = useRef<echarts.ECharts | null>(null);

  useEffect(() => {
    if (!ref.current) return;
    const make = () => {
      chart.current?.dispose();
      chart.current = echarts.init(ref.current!, undefined, { renderer: "canvas" });
      chart.current.setOption(withTheme(option));
    };
    make();
    const ro = new ResizeObserver(() => chart.current?.resize());
    ro.observe(ref.current);
    const mo = new MutationObserver(make); // Hell/Dunkel-Wechsel
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
    return () => { ro.disconnect(); mo.disconnect(); chart.current?.dispose(); chart.current = null; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => { chart.current?.setOption(withTheme(option), true); }, [option]);

  return <div ref={ref} role="img" aria-label={ariaLabel} style={{ height, width: "100%" }} />;
}

export function withTheme(option: EChartsCoreOption): EChartsCoreOption {
  const dark = isDark();
  const text = dark ? "#93a3b8" : "#5b6b7f";
  const line = dark ? "#243049" : "#e3e8ee";
  const o = option as Record<string, unknown>;
  return {
    backgroundColor: "transparent",
    textStyle: { color: text },
    color: [dark ? "#2dd4bf" : "#0f766e", "#f59e0b", "#6366f1", "#ef4444"],
    grid: { left: 8, right: 12, top: 16, bottom: 8, containLabel: true },
    tooltip: { trigger: "axis", confine: true },
    ...o,
    xAxis: withDefaults(o.xAxis, { axisLine: { lineStyle: { color: line } }, axisLabel: { color: text } }),
    yAxis: withDefaults(o.yAxis, { splitLine: { lineStyle: { color: line } }, axisLabel: { color: text } }),
  };
}

/** Achsen dürfen ein Objekt oder ein Array (mehrere Achsen) sein; Standardfarben gelten für jede. */
function withDefaults(axis: unknown, defaults: object): object | object[] {
  return Array.isArray(axis) ? axis.map((a) => ({ ...defaults, ...(a as object) })) : { ...defaults, ...((axis as object) ?? {}) };
}

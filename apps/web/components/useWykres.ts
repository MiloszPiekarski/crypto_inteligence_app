"use client";
import { BarChart, LineChart, ScatterChart } from "echarts/charts";
import {
  AriaComponent,
  DataZoomComponent,
  GridComponent,
  LegendComponent,
  MarkLineComponent,
  TooltipComponent,
} from "echarts/components";
import { type EChartsCoreOption, init, use } from "echarts/core";
import { LegacyGridContainLabel, UniversalTransition } from "echarts/features";
import { SVGRenderer } from "echarts/renderers";
import { type RefObject, useEffect, useRef } from "react";

use([
  LineChart,
  BarChart,
  ScatterChart,
  GridComponent,
  TooltipComponent,
  LegendComponent,
  MarkLineComponent,
  DataZoomComponent,
  AriaComponent,
  UniversalTransition,
  LegacyGridContainLabel,
  SVGRenderer,
]);

/** Wykres ECharts (SVG) w podanym elemencie; animacje zgodnie z przełącznikiem w nagłówku. */
export function useWykres(opcje: EChartsCoreOption): RefObject<HTMLDivElement | null> {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const wykres = init(el, null, { renderer: "svg" });
    const animacja = document.documentElement.dataset.animacje !== "wyl";
    wykres.setOption({ animation: animacja, animationDuration: 700, ...opcje });
    // stan animacji wykresu dla testu (ECharts animuje w JS, poza document.getAnimations())
    el.dataset.animacja = String(wykres.getOption().animation);
    const obserwator = new ResizeObserver(() => wykres.resize());
    obserwator.observe(el);
    return () => {
      obserwator.disconnect();
      wykres.dispose();
    };
  }, [opcje]);
  return ref;
}

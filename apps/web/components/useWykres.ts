"use client";
import type { EChartsCoreOption } from "echarts/core";
import { type RefObject, useEffect, useRef } from "react";
import { useBlisko } from "@/components/useBlisko";
import { naMotyw } from "@/lib/tokeny";

// ECharts (ok. 600 KB) wczytywany dynamicznie przy pierwszym wykresie, nie w paczce pierwszego
// wczytania strony: Lighthouse liczył go do LCP stron z wykresami (aktywo, Laboratorium,
// Trafność modeli; E12-10, docs/gates/G12.md). Jeden import na całą aplikację.
let echarts: Promise<typeof import("echarts/core")> | null = null;

function wczytajEcharts(): Promise<typeof import("echarts/core")> {
  echarts ??= (async () => {
    const [core, wykresy, skladniki, cechy, renderery] = await Promise.all([
      import("echarts/core"),
      import("echarts/charts"),
      import("echarts/components"),
      import("echarts/features"),
      import("echarts/renderers"),
    ]);
    core.use([
      wykresy.LineChart,
      wykresy.BarChart,
      wykresy.ScatterChart,
      skladniki.GridComponent,
      skladniki.TooltipComponent,
      skladniki.LegendComponent,
      skladniki.MarkLineComponent,
      skladniki.DataZoomComponent,
      skladniki.AriaComponent,
      cechy.UniversalTransition,
      cechy.LegacyGridContainLabel,
      renderery.SVGRenderer,
    ]);
    return core;
  })();
  return echarts;
}

/** Wykres ECharts (SVG) w podanym elemencie; animacje zgodnie z przełącznikiem w nagłówku.
 *  Rysowany dopiero, gdy element zbliży się do widoku (`useBlisko`). */
export function useWykres(opcje: EChartsCoreOption): RefObject<HTMLDivElement | null> {
  const ref = useRef<HTMLDivElement>(null);
  const blisko = useBlisko(ref);
  useEffect(() => {
    const el = ref.current;
    if (!el || !blisko) return;
    let zyje = true;
    let sprzatanie = () => {};
    void wczytajEcharts().then(({ init }) => {
      if (!zyje) return;
      const wykres = init(el, null, { renderer: "svg" });
      const animacja = document.documentElement.dataset.animacje !== "wyl";
      wykres.setOption({ animation: animacja, animationDuration: 700, ...naMotyw(opcje) });
      // stan animacji wykresu dla testu (ECharts animuje w JS, poza document.getAnimations())
      el.dataset.animacja = String(wykres.getOption().animation);
      const obserwator = new ResizeObserver(() => wykres.resize());
      obserwator.observe(el);
      sprzatanie = () => {
        obserwator.disconnect();
        wykres.dispose();
      };
    });
    return () => {
      zyje = false;
      sprzatanie();
    };
  }, [opcje, blisko]);
  return ref;
}

import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

afterEach(() => cleanup());

// next/link i next/navigation poza aplikacją Next.js: zwykły odnośnik i stała ścieżka.
vi.mock("next/link", async () => {
  const React = await import("react");
  return {
    default: ({ href, children, scroll: _scroll, ...rest }: Record<string, unknown>) =>
      React.createElement("a", { href, ...rest }, children as never),
  };
});
vi.mock("next/navigation", () => ({
  usePathname: () => "/",
  useRouter: () => ({ refresh: () => undefined }),
}));
// Wykresy ECharts rysują w przeglądarce (sprawdza je Playwright); w jsdom zostaje sam element
// z opisem i dane obok wykresu.
vi.mock("@/components/useWykres", () => ({ useWykres: () => ({ current: null }) }));
// next-intl poza aplikacją (E12-5): tłumaczenia z prawdziwego słownika polskiego (język
// domyślny), więc testy komponentów sprawdzają te same teksty co strona po polsku.
vi.mock("next-intl", async () => {
  const { createTranslator } = await vi.importActual<typeof import("next-intl")>("next-intl");
  const pl = (await import("@/messages/pl.json")).default;
  return {
    useLocale: () => "pl",
    useTranslations: (namespace?: string) =>
      createTranslator({ locale: "pl", messages: pl, namespace: namespace as never }),
  };
});

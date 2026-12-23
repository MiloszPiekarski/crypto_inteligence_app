// Kolejność czwórek odpowiada arkuszom tekstur. Identyfikatory są niezależne
// od historycznych nazw teł, które kilka zakładek dzieli ze sobą.
export const pokoje = [
  ["", "Centrala", "#71efff"],
  ["rynek", "Rynek", "#57fbb0"],
  ["sygnaly", "Sygnały", "#ff8654"],
  ["aktywa", "Analiza aktywa", "#65b3ff"],
  ["laboratorium", "Laboratorium", "#cc85ff"],
  ["metody", "Trafność modeli", "#ffd07a"],
  ["mozg", "Mózg AI", "#ff75aa"],
  ["zapytaj", "Zapytaj rynek", "#62e9ff"],
  ["skaner", "Skaner", "#58ffbc"],
  ["alerty", "Alerty", "#ff7975"],
  ["konto", "Konto", "#ffd095"],
  ["prywatnosc", "Prywatność", "#96c6ff"],
] as const;
export const arkusze = ["panorama", "badania", "administracja"].map((n) => "/kino/" + n + ".webp");
export function numerPokoju(adres: string) {
  return pokoje.findIndex(([s]) => s === adres.split(/[/?#]/)[1]);
}
export function kadrPokoju(i: number) {
  return {
    backgroundImage: "url(" + arkusze[Math.floor(i / 4)] + ")",
    backgroundPosition: (i % 2 ? "100%" : "0%") + " " + (i % 4 > 1 ? "100%" : "0%"),
  };
}

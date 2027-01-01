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
export function numerPokoju(adres: string) {
  return pokoje.findIndex(([s]) => s === adres.split(/[/?#]/)[1]);
}

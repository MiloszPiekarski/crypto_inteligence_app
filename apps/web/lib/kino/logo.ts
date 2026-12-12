/** Próbkowanie `logo.png` do cząstek: kształt i kolory kozy 1:1 z pikseli obrazu. */
import type { ProbkiLogo } from "@/lib/kino/uklad";

/** Piksel wchodzi do kozy, gdy jest wyraźnie widoczny; miękka poświata (półprzezroczysta
 * czerń wokół znaku) zostaje poza kształtem, żeby kontur był ostry. */
const PROG_KRYCIA = 0.5;

export async function probkujLogo(adres: string, maksProbek: number): Promise<ProbkiLogo> {
  const obraz = new Image();
  obraz.decoding = "async";
  obraz.src = adres;
  await obraz.decode();
  const szer = obraz.naturalWidth;
  const wys = obraz.naturalHeight;
  const plotno = document.createElement("canvas");
  plotno.width = szer;
  plotno.height = wys;
  const ctx = plotno.getContext("2d", { willReadFrequently: true });
  if (!ctx) throw new Error("brak kontekstu 2D");
  ctx.drawImage(obraz, 0, 0);
  const piksele = ctx.getImageData(0, 0, szer, wys).data;
  let widoczne = 0;
  for (let i = 3; i < piksele.length; i += 4)
    if ((piksele[i] as number) / 255 >= PROG_KRYCIA) widoczne++;
  // krok siatki tak, żeby zmieścić się w budżecie cząstek, bez losowych dziur w kształcie
  const krok = Math.max(1, Math.ceil(Math.sqrt(widoczne / maksProbek)));
  const dane: number[] = [];
  for (let y = 0; y < wys; y += krok) {
    for (let x = 0; x < szer; x += krok) {
      const o = (y * szer + x) * 4;
      const a = (piksele[o + 3] as number) / 255;
      if (a < PROG_KRYCIA) continue;
      dane.push(
        x + krok / 2,
        y + krok / 2,
        (piksele[o] as number) / 255,
        (piksele[o + 1] as number) / 255,
        (piksele[o + 2] as number) / 255,
        a,
      );
    }
  }
  return { szer, wys, dane: new Float32Array(dane), liczba: dane.length / 6 };
}

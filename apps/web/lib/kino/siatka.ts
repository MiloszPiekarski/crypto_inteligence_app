export function siatka(nr?: number) {
  const punkty: number[] = [];
  let id = 0;
  // Sześć ścian znormalizowanych dla materiału i lokalnego układu ekranu.
  function bryla(
    x: number,
    y: number,
    z: number,
    w: number,
    h: number,
    d: number,
    kolor: number,
    mat = 0,
    czesc = 0,
  ) {
    const r = (kolor >> 16) / 255,
      g = ((kolor >> 8) & 255) / 255,
      b = (kolor & 255) / 255;
    for (let i = 0; i < 6; i++) {
      // Podłoże widzimy zawsze od góry. Nie wypełniamy ekranu drugi raz spodem bryły.
      if (mat === 14 && i !== 3) continue;
      const znak = i % 2 ? 1 : -1;
      for (const j of [0, 1, 2, 2, 1, 3]) {
        const a = j % 2,
          bok = j >> 1;
        const X = i < 2 ? znak * 0.5 : a - 0.5;
        const Y = i >= 2 && i < 4 ? znak * 0.5 : bok - 0.5;
        const Z = i >= 4 ? znak * 0.5 : i < 2 ? a - 0.5 : bok - 0.5;
        punkty.push(
          x + X * w,
          y + Y * h,
          z + Z * d,
          i < 2 ? znak : 0,
          i >= 2 && i < 4 ? znak : 0,
          i >= 4 ? znak : 0,
          r,
          g,
          b,
          a,
          bok,
          id,
          mat,
          czesc,
        );
      }
    }
  }
  const stal = 0x605d56,
    metal = 0x2e2e32,
    noc = 0x131319,
    lampa = 0xffba72;
  function ekran(x: number, y: number, z: number, w: number, h: number) {
    bryla(x, y, z, w + 0.12, h + 0.12, 0.115, noc);
    bryla(x, y, z + 0.065, w, h, 0.025, 0, 2);
  }
  function kwiat(x: number, z: number) {
    bryla(x, 0.24, z, 0.54, 0.48, 0.54, stal);
    bryla(x, 0.49, z, 0.48, 0.035, 0.48, noc);
    for (let i = 0; i < 11; i++) {
      const r = 0.1 + (0.16 * (i % 3)) / 2;
      const h = 0.25 + (0.37 - r) * 2.3;
      bryla(
        x + Math.cos(i * 2) * r,
        0.49 + h / 2,
        z + Math.sin(i * 2) * r,
        0.115,
        h,
        0.14,
        i % 2 ? 0x3bc59b : 0x19826c,
      );
    }
  }
  for (id = nr ?? 0; id < (nr === undefined ? 5 : nr + 1); id++) {
    if (nr !== undefined) {
      bryla(5.65, 0, 0, 6.2, 0.45, 0.01, metal, 10, -10);
      bryla(0, -3.76, 0, 0.5, 4.9, 0.01, metal, 10, 0);
    }
    if (nr !== undefined) {
      // Posadzka techniczna i podświetlone szyny pod modułem.
      bryla(0, -0.98, 0, 76, 0.12, 36, 0, 14);
      for (const znak of [-1, 1]) {
        for (let j = 0; j < 3; j++) {
          bryla(znak * 10, -0.54, j * 0.26 - 0.25, 19, 0.13, 0.18, metal, 11);
          bryla(znak * 10, -0.46, j * 0.26 - 0.25, 19, 0.04, 0.044, 0, 18);
        }
      }
    }
    bryla(0, -0.38, 0, 5.86, 0.71, 4.84, metal);
    bryla(0, -0.22, 0, 5.91, 0.055, 4.88, 0, 5);
    bryla(0, -0.055, 0, 5.98, 0.13, 4.93, stal, 3);
    bryla(0, 1.56, -2.34, 5.98, 3.12, 0.23, metal);
    bryla(0, 3.17, -2.31, 6.02, 0.17, 0.43, stal);
    bryla(0, 3.06, -2.05, 3.16, 0.07, 0.08, lampa, 1);
    if (nr === undefined && id < 3) bryla(0, -1.55, 0, 5.77, 1.95, 4.72, metal, 9);
    // Segmenty nadproża, szafki i stosy dokumentów.
    for (const j of [-2, -1, 0, 1, 2]) bryla(j * 1.16, 3.27, -2.31, 1.13, 0.06, 0.39, metal);
    const sx = id % 2 ? 1 : -1;
    bryla(sx * 2.41, 0.46, 0.95, 0.62, 0.9, 1.7, metal);
    bryla(sx * 2.41, 0.93, 0.95, 0.66, 0.07, 1.78, 0xb78558);
    for (let j = 0; j < 6; j++) {
      bryla(
        sx * 2.41,
        1.12 + (j % 2) * 0.04,
        0.32 + j * 0.13,
        0.38,
        0.31 + (j % 2) * 0.08,
        0.105,
        j % 3 ? 0x975b3f : 0xe3b379,
      );
      bryla(sx * 2.41, 1 + j * 0.054, 1.44, 0.44, 0.045, 0.55, j % 2 ? 0xf8d7a8 : 0xa8835d);
    }
    for (const s of [-1, 1]) {
      bryla(s * 2.85, 1.55, -2.13, 0.28, 3.19, 0.38, stal);
      bryla(s * 2.88, 1.54, -1.91, 0.08, 2.68, 0.04, lampa, 1);
      if (s < 0 && (id === 2 || id === 6 || id === 8 || id === 9)) {
        for (const k of [-1, 0, 1]) {
          bryla(-2.75, 1.32, k * 0.84 - 0.45, 0.35, 2.64, 0.8, noc);
          for (let j = 0; j < 9; j++) {
            bryla(-2.57, 0.25 + j * 0.26, k * 0.84 - 0.45, 0.02, 0.17, 0.63, metal);
            bryla(-2.54, 0.25 + j * 0.26, k * 0.84 - 0.58, 0.03, 0.038, 0.25, 0, 5);
          }
        }
      } else if (s < 0 && id !== 0 && id !== 7) {
        bryla(-2.88, 1.39, -0.78, 0.14, 2.78, 2.98, metal);
        for (let k = 0; k < 7; k++) bryla(-2.78, 1.52, -2 + k * 0.4, 0.07, 2.5, 0.09, 0x9a704b);
        bryla(-2.88, 2.83, -0.78, 0.18, 0.04, 3, lampa, 1);
      }
      bryla(s * 2.88, 0.38, 0.08, 0.14, 0.76, 4.59, metal);
      bryla(s * 2.88, 0.8, 0.13, 0.17, 0.035, 4.48, 0, 5);
      bryla(s * 1.29, 0.45, -1.19, 0.17, 0.9, 0.89, metal);
      bryla(s * 1.3, 0.15, -1.19, 0.18, 0.08, 0.9, 0, 5);
      if (id === 5 || id === 7 || id === 11) {
        // Regały w archiwum, czytelni i sali rozmów.
        for (let j = 0; j < 5; j++) {
          bryla(s * 2.13, 0.23 + j * 0.53, -1.95, 0.87, 0.055, 0.6, 0xb38c5e);
          for (let k = 0; k < 6; k++)
            bryla(
              s * 2.13 - 0.32 + k * 0.127,
              0.44 + j * 0.53,
              -1.91,
              0.099,
              0.31 + 0.055 * ((j + k) % 3),
              0.36,
              [0x735644, 0xded1b9, 0xb98663, 0x707f84][(k + j) % 4] ?? metal,
            );
        }
        continue;
      }
      if (id === 0 || id === 3 || id === 4) {
        for (let j = 0; j < 3; j++) ekran(s * 2.19, 0.7 + j * 0.79, -1.99, 0.79, 0.62);
        continue;
      }
      bryla(s * 2.12, 1.33, -1.79, 0.73, 2.66, 0.75, noc);
      for (let j = 0; j < 8; j++) {
        if (id === 10) {
          bryla(s * 2.12, 0.23 + j * 0.315, -1.39, 0.66, 0.295, 0.07, stal);
          bryla(s * 2.12, 0.23 + j * 0.315, -1.32, 0.16, 0.06, 0.05, lampa, 1);
          continue;
        }
        bryla(s * 2.12, 0.23 + j * 0.315, -1.39, 0.64, 0.25, 0.07, metal);
        bryla(
          s * 2.12 - 0.14,
          0.24 + j * 0.315,
          -1.34,
          0.26,
          0.029,
          0.03,
          j % 3 === 0 ? lampa : 0x4697fe,
          1,
        );
        bryla(s * 2.12 + 0.22, 0.24 + j * 0.315, -1.34, 0.052, 0.05, 0.03, 0, 5);
      }
    }
    if (id % 3 === 0) ekran(0, 2.13, -2.13, 3.22, 1.48);
    else if (id % 3 === 1) for (const i of [-1, 1]) ekran(i * 0.83, 2.13, -2.13, 1.49, 1.38);
    else {
      ekran(-0.55, 2.13, -2.13, 2.07, 1.46);
      for (const i of [-1, 1]) ekran(1.12, 2.13 + i * 0.4, -2.13, 0.92, 0.65);
    }
    for (const x of [-1, 1]) {
      bryla(x * 0.97, 0.9, -0.76, 0.18, 0.22, 0.19, 0xfadeba);
      bryla(x * 1.56, 1.1, -0.98, 0.12, 0.19, 0.13, 0xf3e8d5);
    }
    bryla(0, 0.93, -1.1, 3.42, 0.16, 1.16, 0xa87347);
    bryla(0, 0.82, -0.54, 3.38, 0.037, 0.05, lampa, 1);
    for (const s of [-1, 0, 1]) {
      bryla(s * 1.04, 1.21, -1.16, 0.08, 0.36, 0.09, metal);
      ekran(s * 1.04, 1.41, -1.12, 0.87, 0.46);
      bryla(s * 1.04, 1.03, -0.72, 0.55, 0.04, 0.18, noc);
    }
    kwiat(id % 2 ? -2.31 : 2.31, 0.47);
    // Sylwetki w skali makiety. Kanał dziesiątek oznacza stanowisko,
    // jednostki opisują korpus, nogi, ręce i głowę.
    for (let a = 0; a < 3; a++) {
      const part = a * 10,
        kurtka = [0xff842d, 0x54e7ce, 0x699cff, 0xd682ff, 0xffcc3c][(id + a * 2) % 5] ?? stal;
      const twarz = metal;

      bryla(0, 0.68, 0, 0.32, 0.43, 0.26, kurtka, 0, part + 1);
      bryla(0, 0.68, 0.14, 0.22, 0.13, 0.025, noc, 0, part + 1);
      bryla(0, 0.91, 0, 0.2, 0.11, 0.17, metal, 0, part + 1);
      bryla(0, 1.14, 0, 0.46, 0.39, 0.394, kurtka, 0, part + 6);
      bryla(0, 1.14, 0.205, 0.399, 0.285, 0.038, noc, 6, part + 6);
      bryla(0, 1.14, -0.196, 0.28, 0.075, 0.018, metal, 0, part + 6);
      bryla(0, 1.41, 0, 0.029, 0.18, 0.029, metal, 0, part + 6);
      bryla(0, 1.5, 0, 0.069, 0.069, 0.069, kurtka, 1, part + 6);
      for (const s of [-1, 1]) {
        bryla(s * 0.082, 1.14, 0.229, 0.046, 0.114, 0.018, 0xbcffff, 1, part + 6);
        bryla(s * 0.235, 1.11, 0, 0.05, 0.19, 0.18, metal, 0, part + 6);
        bryla(s * 0.265, 1.11, 0, 0.03, 0.105, 0.116, kurtka, 1, part + 6);
      }
      for (const dir of [-1, 1]) {
        const j = dir === 1 ? 0 : 1;
        bryla(dir * 0.084, 0.28, 0, 0.134, 0.45, 0.158, metal, 0, part + 2 + j);
        bryla(dir * 0.084, 0.058, 0.018, 0.139, 0.095, 0.205, noc, 0, part + 2 + j);
        bryla(dir * 0.212, 0.72, 0, 0.099, 0.33, 0.142, kurtka, 0, part + 4 + j);
        bryla(dir * 0.212, 0.51, 0.026, 0.088, 0.11, 0.107, twarz, 0, part + 4 + j);
      }
    }
    for (let j = 0; j <= id; j++) bryla((j - id * 0.5) * 0.24, -0.48, 2.44, 0.13, 0.15, 0.05, 0, 5);
  }
  if (nr === undefined) {
    id = -1;
    bryla(0, -0.32, 0, 5.91, 0.56, 4.87, metal);
    bryla(0, -0.02, 0, 5.95, 0.09, 4.9, stal, 3);
    for (let i = 0; i < 32; i++) {
      const a = (i * Math.PI) / 16;
      bryla(Math.cos(a) * 1.67, 0.12, Math.sin(a) * 1.67, 0.24, 0.2, 0.24, metal);
      bryla(Math.cos(a) * 1.67, 0.24, Math.sin(a) * 1.67, 0.14, 0.04, 0.14, 0, 5);
    }
    for (let i = 0; i < 210; i++) {
      const a = i * 2.4,
        h = 1 - (2 * i) / 210,
        r = Math.sqrt(1 - h * h);
      bryla(Math.cos(a) * r, 1.68 + h, Math.sin(a) * r, 0.055, 0.055, 0.055, 0, 8);
    }
  }
  return new Float32Array(punkty);
}

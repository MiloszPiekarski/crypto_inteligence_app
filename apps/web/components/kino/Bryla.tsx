// Ryciny identyfikujące obszary aplikacji. To dekoracje, bez osi i danych rynkowych.
const ksztalty = {
  alerty: [68, 43, 3, 80],
  brak: [62, 35, 7, 200],
  aktywa: [68, 37, 3, 110],
  laboratorium: [55, 34, 2, 180],
  sygnaly: [64, 25, 5, 45],
  metody: [48, 35, 1, 125],
  mozg: [65, 55, 3, 154],
  zapytaj: [51, 34, 6, 300],
  skaner: [64, 43, 1, 18],
  konto: [47, 58, 4, 185],
  prywatnosc: [46, 43, 1, 165],
} as const;
export function Bryla({ typ }: { typ: keyof typeof ksztalty }) {
  const [r, s, faza, obrot] = ksztalty[typ];
  const id = "szklo-" + typ;
  return (
    <svg aria-hidden="true" className="bryla" viewBox="0 0 360 228" fill="none">
      <defs>
        <linearGradient id={id} x2=".85" y2="1">
          <stop stopColor="#ffce97" />
          <stop offset=".27" stopColor="#fca7bd" />
          <stop offset=".52" stopColor="#ede8ff" />
          <stop offset=".75" stopColor="#ab87ff" />
          <stop offset="1" stopColor="#5a49bc" />
        </linearGradient>
      </defs>
      <g stroke={`url(#${id})`} transform="translate(180 114) rotate(-16)">
        <ellipse rx="165" ry="52" strokeDasharray="1 5" opacity=".7" />
        <ellipse rx="145" ry="87" opacity=".2" strokeWidth=".75" />
        <g className="bryla-rdzen">
          {Array.from({ length: 52 }, (_, i) => {
            const t = (i / 52) * Math.PI * 2;
            const x = Math.cos(t) * r,
              y = Math.sin(t) * r * 0.69;
            const ruch = Math.sin(t * faza);
            return (
              <ellipse
                key={t}
                transform={`translate(${x.toFixed(2)} ${y.toFixed(2)}) rotate(${Math.round((t * 180) / Math.PI + obrot + ruch * 42)})`}
                rx={s}
                ry={Math.round(24 + 14 * ruch)}
                opacity={0.45 + 0.38 * Math.cos(t)}
              />
            );
          })}
        </g>
        <circle cx="-165" r="3" fill="#ffb586" />
        <circle cx="165" r="3" fill="#dfc3ff" />
      </g>
    </svg>
  );
}

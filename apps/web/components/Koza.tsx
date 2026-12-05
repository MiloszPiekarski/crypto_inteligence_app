/** Koza GoatCash (własny rysunek wektorowy). Dekoracja z przekazem: stoi tam, gdzie wskazuje
 * opis obok (lider dnia, reżim rynku, pozycja agenta), więc dla czytnika jest ukryta. */
export type RuchKozy = "stoi" | "idzie" | "skacze" | "drzy";

export function Koza({
  ruch = "stoi",
  rozmiar = 48,
  wLewo = false,
}: {
  ruch?: RuchKozy;
  rozmiar?: number;
  wLewo?: boolean;
}) {
  return (
    <svg
      className={`koza koza--${ruch}${wLewo ? " koza--w-lewo" : ""}`}
      width={(rozmiar * 64) / 48}
      height={rozmiar}
      viewBox="0 0 64 48"
      aria-hidden="true"
      focusable="false"
    >
      <g className="koza__cialo">
        <path
          className="koza__rog"
          d="M47 9.5C45 2 38 -1 31 3c6 0 9.500 3 12.500 9z M49.500 9C48.500 3.500 44 0.500 39 1.500c4.500 1 6.500 4 8 8z"
        />
        <path d="M13 22q10-6 25-3l6 3q2 8-4 10H18q-8-2-5-10z" />
        <path d="M38 20l8-11 8 2 3.500 4.500-5 2-4-.5-3.500 7z" />
        <path d="M52.500 17.500l-1 6-2.500-6z" />
        <path d="M45 10l-4.500 2 4.500 1.500z" />
        <path d="M13.500 22l-4-3 3 6.500z" />
        <circle className="koza__oko" cx="50.500" cy="12.700" r="0.900" />
      </g>
      <g className="koza__nogi koza__nogi--a">
        <path d="M37.500 30h3l.5 15h-3z" />
        <path d="M17.500 30h3.500l-1 15h-3z" />
      </g>
      <g className="koza__nogi koza__nogi--b">
        <path d="M32.500 30h3l-.5 15h-3z" />
        <path d="M23 30h3.500v15h-3z" />
      </g>
    </svg>
  );
}

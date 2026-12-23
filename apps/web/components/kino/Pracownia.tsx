import { agent, KOLEJNOSC_AGENTOW } from "@/lib/etykiety";

// Rzut aksonometryczny stanowiska. Każdy pokój prowadzi do odpowiedniej karty.
function Pokoj({ nr }: { nr: number }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 220 178" strokeLinejoin="round">
      <path fill="#060b14" d="m4 118 106-53 106 53v9l-106 50L4 127Z" />
      <path fill="#293b56" stroke="#68839f" d="m4 111 106-53 106 53v9l-106 51L4 120Z" />
      <path fill="#18283c" stroke="#507192" d="m4 111 106-53 106 53-106 51Z" />
      <path
        stroke="#32465d"
        fill="none"
        d="m31 98 105 51m-79-64 105 51M84 72l105 51M31 123l105-51m-79 64 105-51m-78 64 105-51"
      />
      <path fill="#243750" stroke="#57708d" d="M4 111V60L110 7v51Z" />
      <path fill="#101d30" stroke="#57708d" d="M110 7l106 53v51L110 58Z" />
      <path stroke="currentColor" strokeWidth="2" opacity=".8" d="m8 64 102-51 102 51" />
      <g transform="matrix(1 -.5 0 1 28 61)">
        <rect width="70" height="34" rx="3" fill="#071320" stroke="#426183" />
        <path d="M6 9h58M6 17h58M6 25h58M19 4v26M34 4v26M49 4v26" stroke="#193850" />
        <path
          stroke="currentColor"
          fill="none"
          strokeWidth="2"
          d={
            [
              "M5 26l11-9 7 4 12-11 9 6L63 5",
              "M5 20h14l5-12 10 19 7-14 6 7h17",
              "M7 23h9V9h13v14h12V6h13v10h10",
              "M5 12h19m-19 6h37M5 24h53",
              "M6 28Q30 5 41 16t23-9",
            ][nr]
          }
        />
      </g>
      <g transform="matrix(1 .5 0 1 130 36)">
        <rect width="54" height="32" rx="2" fill="#060e1c" stroke="#485c76" />
        <path stroke="#6889b5" strokeWidth="2" d="M6 7h20M6 13h32M6 19h17M6 25h39" />
        <path stroke="currentColor" strokeWidth="3" d="M42 7h6M27 19h11" />
      </g>
      <path fill="#0d1929" d="M37 94v16l18 9v-17l42-21v-16Z" />
      <path fill="#64829a" stroke="#8aacc8" d="m34 92 54-27 24 12-54 27Z" />
      <path fill="#0b1624" stroke="currentColor" d="M50 89V73l29-14v16Z" />
      <path fill="currentColor" opacity=".5" d="m61 93 19-10 7 3-19 10Z" />
      <path fill="#081321" d="M137 89v14l27 14V98Z" />
      <path fill="#9a7956" d="m135 87 15-8 30 15-15 8Z" />
      <path fill="#10233a" stroke="#7194bb" d="m148 86 1-16 20 10v16Z" />
      <path stroke="#ffca83" strokeWidth="2" d="m151 80 14 7" />
      <g className="robot">
        <ellipse cx="100" cy="125" rx="18" ry="6" fill="#060c18" />
        <path stroke="#85a1c4" strokeWidth="6" d="M94 116v8m12-8v8" />
        <rect x="88" y="98" width="23" height="20" rx="7" fill="currentColor" />
        <rect x="84" y="78" width="32" height="26" rx="10" fill="currentColor" />
        <rect x="85" y="84" width="24" height="14" rx="6" fill="#091725" />
        <path
          stroke="currentColor"
          strokeWidth="3"
          strokeLinecap="round"
          d="M91 90v2m10-2v2M100 78v-6"
        />
        <circle cx="100" cy="71" r="3" fill="#fff" />
        <path
          d="m86 105-6-5m33 6 6-5"
          stroke="currentColor"
          strokeWidth="5"
          strokeLinecap="round"
        />
      </g>
      <path d="m110 162 34-16" stroke="currentColor" strokeWidth="2" />
    </svg>
  );
}
export function Pracownia() {
  return (
    <nav className="pracownia" aria-label="Stanowiska agentów">
      {KOLEJNOSC_AGENTOW.map((nazwa, i) => (
        <a key={nazwa} href={`#agent-${nazwa}`}>
          <Pokoj nr={i} />
          <span>{agent(nazwa)} ↘</span>
        </a>
      ))}
    </nav>
  );
}

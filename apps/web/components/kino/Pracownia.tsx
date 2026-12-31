import { KOLEJNOSC_AGENTOW } from "@/lib/etykiety";
import { type NapisyBiura, napisyBiura } from "@/lib/napisy";
import pl from "@/messages/pl.json";
import { WirtualneBiuro } from "./WirtualneBiuro";

// Rzut aksonometryczny stanowiska. Każdy pokój prowadzi do odpowiedniej karty.
function Pokoj({ nr }: { nr: number }) {
  const id = `kabina-${nr}`;
  return (
    <svg aria-hidden="true" viewBox="0 0 220 178" strokeLinejoin="round">
      <defs>
        <linearGradient id={id} x2=".6" y2="1">
          <stop stopColor="#554872" />
          <stop offset=".58" stopColor="#2a2543" />
          <stop offset="1" stopColor="#17172d" />
        </linearGradient>
        <radialGradient id={id + "-aura"}>
          <stop stopColor="currentColor" stopOpacity=".32" />
          <stop offset="1" stopColor="currentColor" stopOpacity="0" />
        </radialGradient>
      </defs>
      <path fill="#060b14" d="m4 118 106-53 106 53v9l-106 50L4 127Z" />
      <path fill="#293b56" stroke="#68839f" d="m4 111 106-53 106 53v9l-106 51L4 120Z" />
      <path fill={`url(#${id})`} stroke="#507192" d="m4 111 106-53 106 53-106 51Z" />
      <path
        stroke="#32465d"
        fill="none"
        d="m31 98 105 51m-79-64 105 51M84 72l105 51M31 123l105-51m-79 64 105-51m-78 64 105-51"
      />
      <path fill={`url(#${id})`} stroke="#57708d" d="M4 111V60L110 7v51Z" />
      <path fill="#201d36" stroke="#57708d" d="M110 7l106 53v51L110 58Z" />
      <path stroke="currentColor" strokeWidth="2" opacity=".8" d="m8 64 102-51 102 51" />
      <ellipse fill={`url(#${id}-aura)`} cx="105" cy="110" rx="86" ry="38" />
      <path d="M7 119l103 50 103-50" fill="none" stroke="currentColor" opacity=".65" />
      <path d="M16 64l19-9m49-25 18-9m20 2 21 10m48 25 19 9" strokeWidth="3" stroke="#ffcd90" />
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
      <g transform="matrix(1 .5 0 1 189 63)">
        <rect width="17" height="42" rx="2" fill="#0f0d19" stroke="#72628d" />
        {[5, 12, 19, 26, 33].map((y) => (
          <g key={y}>
            <path d={`M2 ${y}h13`} stroke="#393450" strokeWidth="4" />
            <circle cx="12" cy={y} r="1" fill={y === 19 ? "#ffcd90" : "currentColor"} />
          </g>
        ))}
      </g>
      <path d="m17 104 3 12 10 5 6-3 2-13-13-5Z" fill="#958cba" />
      <path d="m17 104 12 5 9-4-12-5Z" fill="#282436" />
      <path
        d="M28 105Q11 104 12 89q13 4 16 16M28 105q-8-14 2-25 6 16-2 25M28 105q4-14 13-13-2 11-13 13"
        fill="#62b99f"
      />
      <path d="m132 120 11-6 18 9-12 6z" fill="#d5c5ae" />
      <path d="m137 120 10 5m-6-7 6 3" stroke="#6e586c" />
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
        <path d="M96 111h7" stroke="#24203e" strokeWidth="3" />
        <path d="M110 87v9" stroke="#fff" opacity=".65" strokeWidth="2" />
        <path
          d={
            [
              "M85 82h22",
              "M84 88h-3v8h3m31-8h3v8h-3",
              "M93 79l-5-6m18 6 5-6",
              "M87 79l10-5 12 5",
              "M93 77h13",
            ][nr]
          }
          fill="none"
          stroke="currentColor"
          strokeWidth="4"
        />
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
export function Pracownia({ napisy: n = napisyBiura(pl) }: { napisy?: NapisyBiura }) {
  return (
    <>
      <WirtualneBiuro napisy={n} />
      <nav className="pracownia" aria-label={n.stanowiska}>
        {KOLEJNOSC_AGENTOW.map((nazwa, i) => (
          <a key={nazwa} href={`#agent-${nazwa}`}>
            <Pokoj nr={i} />
            <span>{n.agenci[i]?.nazwa} ↘</span>
          </a>
        ))}
      </nav>
    </>
  );
}

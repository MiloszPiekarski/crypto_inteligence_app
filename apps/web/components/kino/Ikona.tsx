const kreski = {
  start: "M3 10 12 3l9 7v10H15v-6H9v6H3Z",
  rynek: "M5 4v16M3 8h4v7H3zM12 2v19M10 5h4v6h-4zM19 7v15M17 11h4v6h-4z",
  alerty: "M5 10a7 7 0 0 1 14 0v4l2 4H3l2-4zM10 21h4M12 1v2",
  aktywo: "M12 2 22 12 12 22 2 12Z M8 12h8",
  laboratorium: "M9 3h6M10 3v7L4 19q-1 2 2 2h12q3 0 2-2l-6-9V3M8 14h8",
  sygnaly: "M2 13h5l3-9 4 16 3-10 2 3h3",
  metody: "M3 20h18M5 16v-4m6 4V8m6 8V4",
  mozg: "M5 5h14v14H5zM9 9h6v6H9zM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3",
  zapytaj: "M4 4h16v13H9l-5 4ZM8 9h8m-8 4h4",
  skaner: "M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6m0-3h18",
};
export function Ikona({ nazwa }: { nazwa: keyof typeof kreski }) {
  return (
    <svg
      width="17"
      height="17"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinejoin="round"
      strokeLinecap="round"
      aria-hidden="true"
    >
      <path d={kreski[nazwa]} />
    </svg>
  );
}

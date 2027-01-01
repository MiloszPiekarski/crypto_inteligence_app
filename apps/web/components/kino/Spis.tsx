export function Spis({
  sekcje,
  etykieta = "Przejdź do sekcji",
}: {
  sekcje: readonly (readonly [string, string])[];
  /** nazwa nawigacji w języku interfejsu (E12, EN część 3) */
  etykieta?: string;
}) {
  return (
    <nav aria-label={etykieta} className="spis">
      {sekcje.map(([id, label]) => (
        <a key={id} href={`#${id}`}>
          {label}
        </a>
      ))}
    </nav>
  );
}

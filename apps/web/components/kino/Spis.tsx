export function Spis({ sekcje }: { sekcje: readonly (readonly [string, string])[] }) {
  return (
    <nav aria-label="Przejdź do sekcji" className="spis">
      {sekcje.map(([id, label]) => (
        <a key={id} href={`#${id}`}>
          {label}
        </a>
      ))}
    </nav>
  );
}

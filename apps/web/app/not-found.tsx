import Link from "next/link";

export default function BrakStrony() {
  return (
    <>
      <h1>Nie ma takiej strony</h1>
      <p>Pod tym adresem nic nie ma. Lista wszystkich par jest w przeglądzie rynku.</p>
      <p>
        <Link href="/">Przegląd rynku</Link>
      </p>
    </>
  );
}

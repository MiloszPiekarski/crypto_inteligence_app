"use client";

export default function BladWidoku({ reset }: { error: Error; reset: () => void }) {
  return (
    <div className="stan stan--blad" role="alert" data-stan="blad">
      <span className="stan__ikona" aria-hidden="true">
        ⚠
      </span>
      <div className="stos-maly">
        <h1 className="stan__tytul">Nie udało się pokazać tego widoku</h1>
        <p>Wystąpił błąd po stronie aplikacji. Dane nie zostały zmienione.</p>
        <div>
          <button type="button" className="przycisk przycisk--maly" onClick={reset}>
            Spróbuj ponownie
          </button>
        </div>
      </div>
    </div>
  );
}

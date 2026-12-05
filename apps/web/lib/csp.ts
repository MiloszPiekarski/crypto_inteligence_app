/** Polityka CSP panelu. Przeglądarka łączy się tylko z własnym adresem (dane z API pobiera
 * serwer Next.js), więc `connect-src` to `'self'`. Style w atrybutach są dozwolone, bo
 * wykresy (ECharts SVG) i pozycje elementów sceny ustawiają je w atrybucie `style`. */
export function contentSecurityPolicy(nonce: string, dev: boolean): string {
  return [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${dev ? " 'unsafe-eval'" : ""}`,
    // tryb deweloperski wstrzykuje style bez nonce (podmiana modułów na gorąco)
    dev ? "style-src 'self' 'unsafe-inline'" : `style-src 'self' 'nonce-${nonce}'`,
    "style-src-attr 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "font-src 'self'",
    `connect-src 'self'${dev ? " ws:" : ""}`,
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ].join("; ");
}

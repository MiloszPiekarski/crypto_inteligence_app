/** Polityka CSP panelu. Przeglądarka łączy się tylko z własnym adresem (dane z API pobiera
 * serwer Next.js), więc `connect-src` to `'self'`. Style w atrybutach są dozwolone, bo
 * wykresy (ECharts SVG) i pozycje elementów sceny ustawiają je w atrybucie `style`.
 * `formularze`: dodatkowe źródła `form-action` (strona logowania Google, w testach atrapa). */
export function contentSecurityPolicy(
  nonce: string,
  dev: boolean,
  formularze: readonly string[] = [],
): string {
  return [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${dev ? " 'unsafe-eval'" : ""}`,
    // tryb deweloperski wstrzykuje style bez nonce (podmiana modułów na gorąco)
    dev ? "style-src 'self' 'unsafe-inline'" : `style-src 'self' 'nonce-${nonce}'`,
    "style-src-attr 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "font-src 'self'",
    `connect-src 'self'${dev ? " ws:" : ""}`,
    // PWA (E12-7): service worker i manifest tylko z własnego adresu; jawnie, bo przy
    // 'strict-dynamic' w `script-src` źródło 'self' nie obejmowałoby workera
    "worker-src 'self'",
    "manifest-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    // logowanie: formularz akcji serwera przekierowuje do Google (bez JS przeglądarka
    // sprawdza `form-action` także dla przekierowania; G12p2, F-37)
    ["form-action 'self'", ...formularze].join(" "),
    "frame-ancestors 'none'",
  ].join("; ");
}

/** Kontrola działania procesu panelu (healthcheck kontenera): stała odpowiedź bez układu
 * strony i bez zapytań do API, żeby awaria API nie restartowała panelu. */
export const dynamic = "force-dynamic";

export function GET(): Response {
  return new Response("ok\n", {
    status: 200,
    headers: { "content-type": "text/plain; charset=utf-8", "cache-control": "no-store" },
  });
}

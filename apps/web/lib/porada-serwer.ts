import { cookies } from "next/headers";
import { CIASTECZKO_PORADY, PORADA_ZWINIETA } from "@/lib/porada";

/** Czy użytkownik zwinął baner porady w tej sesji (ciasteczko `porada`); tylko na serwerze. */
export async function poradaZwinieta(): Promise<boolean> {
  return (await cookies()).get(CIASTECZKO_PORADY)?.value === PORADA_ZWINIETA;
}

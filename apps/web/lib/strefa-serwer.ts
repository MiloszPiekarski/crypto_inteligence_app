import { cookies } from "next/headers";
import { CIASTECZKO_STREFY, poprawnaStrefa } from "@/lib/strefa";

/** Strefa czasu bieżącego żądania (ciasteczko `strefa`); tylko na serwerze. */
export async function strefaZadania(): Promise<string> {
  return poprawnaStrefa((await cookies()).get(CIASTECZKO_STREFY)?.value);
}

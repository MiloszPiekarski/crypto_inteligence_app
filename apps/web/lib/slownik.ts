import { getLocale, getMessages } from "next-intl/server";
import { type Jezyk, jezykZCiasteczka } from "@/lib/jezyk";
import type pl from "@/messages/pl.json";

/** Słownik języka żądania dla komponentów serwerowych (E12, EN część 2): typowany dostęp do
 * napisów (kształt = słownik polski) i język do zdań budowanych w kodzie (lib/przeglad.ts).
 * Komponenty klienckie dostają z niego gotowe teksty we właściwościach (lib/napisy.ts). */
export async function slownik(): Promise<{ jezyk: Jezyk; s: typeof pl }> {
  const [locale, messages] = await Promise.all([getLocale(), getMessages()]);
  return { jezyk: jezykZCiasteczka(locale), s: messages as unknown as typeof pl };
}

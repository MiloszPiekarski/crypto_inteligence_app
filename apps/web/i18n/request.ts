import { cookies } from "next/headers";
import { getRequestConfig } from "next-intl/server";
import { CIASTECZKO_JEZYKA, jezykZCiasteczka } from "@/lib/jezyk";

// next-intl bez segmentu [locale] w adresie (E12-5): język z ciasteczka `jezyk`.
export default getRequestConfig(async () => {
  const locale = jezykZCiasteczka((await cookies()).get(CIASTECZKO_JEZYKA)?.value);
  const messages = (await import(`../messages/${locale}.json`)).default;
  return { locale, messages };
});

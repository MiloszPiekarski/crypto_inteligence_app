"use client";
import { useRouter } from "next/navigation";
import { useEffect } from "react";

/** Ekran biurka czyta dane od nowa co kilkanaście sekund, tylko gdy karta jest widoczna. */
export function OdswiezajEkran({ co = 15_000 }: { co?: number }) {
  const router = useRouter();
  useEffect(() => {
    const zegar = setInterval(() => {
      if (document.visibilityState === "visible") router.refresh();
    }, co);
    return () => clearInterval(zegar);
  }, [router, co]);
  return null;
}

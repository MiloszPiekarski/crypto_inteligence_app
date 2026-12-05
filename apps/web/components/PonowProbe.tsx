"use client";
import { useRouter } from "next/navigation";
import { useTransition } from "react";

export function PonowProbe() {
  const router = useRouter();
  const [trwa, start] = useTransition();
  return (
    <button
      type="button"
      className="przycisk przycisk--maly"
      disabled={trwa}
      onClick={() => start(() => router.refresh())}
    >
      {trwa ? "Pobieram…" : "Spróbuj ponownie"}
    </button>
  );
}

// Jedno zdanie na strategię prostym językiem (poprawki interfejsu 10.12.2026, pkt 8)
export const STRATEGIE: { id: string; nazwa: string; opis: string }[] = [
  {
    id: "buy_and_hold",
    nazwa: "Kup i trzymaj",
    opis: "cały kapitał w aktywie od początku do końca okresu; punkt odniesienia dla innych",
  },
  {
    id: "ema_cross",
    nazwa: "Przecięcie EMA",
    opis: "kapitał w aktywie, gdy średnia cena z krótszego okresu jest nad średnią z dłuższego; poza nim, gdy pod nią spada",
  },
  {
    id: "assessment_threshold",
    nazwa: "Sygnał oceny łącznej",
    opis: "kapitał w aktywie, gdy nasza ocena daje szansę wzrostu powyżej progu; poza nim, gdy szansa spada poniżej drugiego progu",
  },
];

// @vitest-environment node
import { writeFileSync } from "node:fs";
import { getSchema } from "better-auth/db";
import { getMigrations } from "better-auth/db/migration";
import { expect, it } from "vitest";
import { opcje } from "@/lib/auth";

/** G6p2 `auth-schema-drift` (ADR-0004 pkt 5): schemat, którego wymagają opcje Better Auth
 * panelu (z wtyczkami `jwt` i `genericOAuth`), ma być w całości w migracjach Alembic. Test
 * uruchamia `scripts/auth_schema_drift.py` z adresem Postgresa po `alembic upgrade head`
 * (zmienna `AUTH_SCHEMA_DRIFT_URL`) i plikiem wyniku (`AUTH_SCHEMA_DRIFT_OUT`); skrypt
 * sprawdza, że wynik jest pusty, a po usunięciu kolumny i tabeli już nie (kontrola działa).
 * `getMigrations` nie porównuje typów, NOT NULL, UNIQUE ani kluczy obcych (recenzja logowania
 * panelu, F2), więc test zapisuje też wymagany schemat (`tabele`: typ, wymagalność, unikalność,
 * odwołanie z akcją przy usunięciu), a skrypt porównuje go z katalogiem Postgresa.
 * Bez tych zmiennych (zwykły `pnpm test`) test jest pomijany. */
const url = process.env.AUTH_SCHEMA_DRIFT_URL;
const wynik = process.env.AUTH_SCHEMA_DRIFT_OUT;

it.skipIf(!url || !wynik)("schemat Better Auth zgodny z migracjami Alembic", async () => {
  const env = {
    ...process.env,
    BETTER_AUTH_URL: "https://app.goatcash.app",
    BETTER_AUTH_SECRET: "kontrola-schematu-bez-sekretu-0123456789",
    AUTH_DATABASE_URL: url,
    GOOGLE_CLIENT_ID: "kontrola-schematu",
    GOOGLE_CLIENT_SECRET: "kontrola-schematu",
    // jak na staging z pocztą: rejestracja e-mailem włączona (schemat jej opcji też musi być
    // w migracjach)
    RESEND_API_KEY: "re_kontrola_schematu",
    GOATCASH_MAIL_FROM: "GoatCash <konto@goatcash.app>",
    GOATCASH_AUTH_TEST_OIDC: undefined,
    GOATCASH_AUTH_TEST_MAIL: undefined,
  };
  const o = opcje(env);
  expect(o.database).not.toHaveProperty("user"); // Postgres, nie adapter w pamięci
  const plan = await getMigrations(o, { throwOnUnsafe: false });
  const opis = {
    toBeCreated: plan.toBeCreated.map((t) => t.table),
    toBeAdded: plan.toBeAdded.map((t) => ({ table: t.table, fields: Object.keys(t.fields) })),
    toBeAddedIndexes: plan.toBeAddedIndexes.map((i) => `${i.table}.${i.name}`),
    unsafeChanges: plan.unsafeChanges,
    schemaProblems: plan.schemaProblems,
    sql: await plan.compileMigrations(),
    tabele: Object.fromEntries(
      Object.entries(getSchema(o)).map(([tabela, t]) => [
        tabela,
        Object.fromEntries(
          Object.entries(t.fields).map(([nazwa, p]) => [
            p.fieldName ?? nazwa,
            {
              type: p.type,
              required: p.required === true,
              unique: p.unique === true,
              references: p.references
                ? { ...p.references, onDelete: p.references.onDelete ?? "cascade" }
                : null,
            },
          ]),
        ),
      ]),
    ),
  };
  writeFileSync(wynik as string, JSON.stringify(opis, null, 2));
  await (o.database as { end: () => Promise<void> }).end();
});

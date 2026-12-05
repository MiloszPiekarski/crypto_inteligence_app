// Start samodzielnego serwera Next.js (output: "standalone") tak, jak w obrazie kontenera:
// pliki statyczne i katalog public leżą obok server.js. Używany lokalnie i w testach E2E.
import { spawn } from "node:child_process";
import { cpSync, existsSync } from "node:fs";
import path from "node:path";

const korzen = path.join(import.meta.dirname, "..");
const serwer = path.join(korzen, ".next", "standalone", "apps", "web");
if (!existsSync(path.join(serwer, "server.js"))) {
  console.error("Brak .next/standalone: najpierw `pnpm build`.");
  process.exit(1);
}
cpSync(path.join(korzen, ".next", "static"), path.join(serwer, ".next", "static"), {
  recursive: true,
});
cpSync(path.join(korzen, "public"), path.join(serwer, "public"), { recursive: true });
const proces = spawn(process.execPath, ["server.js"], {
  cwd: serwer,
  stdio: "inherit",
  env: process.env,
});
for (const sygnal of ["SIGINT", "SIGTERM"]) process.on(sygnal, () => proces.kill(sygnal));
proces.on("exit", (kod) => process.exit(kod ?? 0));

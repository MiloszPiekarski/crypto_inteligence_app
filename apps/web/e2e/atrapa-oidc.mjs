// Atrapa dostawcy OIDC („Google”) do testu logowania (G6p2 `auth-e2e`), bez prawdziwych kluczy
// i bez sieci: discovery, authorize (od razu przekierowuje z kodem, jak Google po wyborze
// konta), token (kod jednorazowy, PKCE S256, dane klienta, ten sam redirect_uri) i userinfo.
// Panel używa jej tylko przy `GOATCASH_AUTH_TEST_OIDC` na adresie pętli zwrotnej (lib/oidc.ts).
// Test ustawia osobę, która „loguje się w Google”: POST /__uzytkownik {"sub","email","name"}.
import { createHash, randomBytes } from "node:crypto";
import { createServer } from "node:http";

const KLIENT = { id: "atrapa", sekret: "atrapa" };
const DOMYSLNY = { sub: "1001", email: "koza.testowa@example.com", name: "Koza Testowa" };

export function uruchom(port, powrot) {
  const baza = `http://127.0.0.1:${port}`;
  const kody = new Map();
  const tokeny = new Map();
  let uzytkownik = DOMYSLNY;
  const wywolania = [];

  const serwer = createServer((req, res) => {
    const url = new URL(req.url ?? "/", baza);
    const kawalki = [];
    req.on("data", (k) => kawalki.push(k));
    req.on("end", () => {
      const tekst = Buffer.concat(kawalki).toString("utf-8");
      const json = (status, dane) => {
        res.writeHead(status, { "content-type": "application/json", "cache-control": "no-store" });
        res.end(JSON.stringify(dane));
      };
      wywolania.push(`${req.method} ${url.pathname}`);
      if (url.pathname === "/__uzytkownik" && req.method === "POST") {
        uzytkownik = { ...DOMYSLNY, ...JSON.parse(tekst || "{}") };
        return json(200, uzytkownik);
      }
      if (url.pathname === "/__wywolania") return json(200, wywolania.splice(0));
      if (url.pathname === "/.well-known/openid-configuration") {
        return json(200, {
          issuer: baza,
          authorization_endpoint: `${baza}/authorize`,
          token_endpoint: `${baza}/token`,
          userinfo_endpoint: `${baza}/userinfo`,
          response_types_supported: ["code"],
          subject_types_supported: ["public"],
          id_token_signing_alg_values_supported: ["RS256"],
          code_challenge_methods_supported: ["S256"],
          token_endpoint_auth_methods_supported: ["client_secret_basic", "client_secret_post"],
        });
      }
      if (url.pathname === "/authorize") {
        const p = url.searchParams;
        const redirect = p.get("redirect_uri") ?? "";
        if (p.get("client_id") !== KLIENT.id || redirect !== powrot)
          return json(400, { error: "invalid_request", opis: "client_id albo redirect_uri" });
        if (p.get("response_type") !== "code" || p.get("code_challenge_method") !== "S256")
          return json(400, { error: "invalid_request", opis: "tylko code + PKCE S256" });
        const kod = randomBytes(16).toString("hex");
        kody.set(kod, { challenge: p.get("code_challenge"), redirect, kto: uzytkownik });
        const cel = new URL(redirect);
        cel.searchParams.set("code", kod);
        cel.searchParams.set("state", p.get("state") ?? "");
        res.writeHead(302, { location: cel.toString() });
        return res.end();
      }
      if (url.pathname === "/token" && req.method === "POST") {
        const p = new URLSearchParams(tekst);
        const basic = (req.headers.authorization ?? "").replace(/^Basic /, "");
        const [id, sekret] = basic
          ? Buffer.from(basic, "base64").toString("utf-8").split(":")
          : [p.get("client_id"), p.get("client_secret")];
        if (id !== KLIENT.id || sekret !== KLIENT.sekret)
          return json(401, { error: "invalid_client" });
        const wpis = kody.get(p.get("code") ?? "");
        kody.delete(p.get("code") ?? "");
        const pkce = createHash("sha256")
          .update(p.get("code_verifier") ?? "")
          .digest("base64url");
        if (!wpis || wpis.redirect !== p.get("redirect_uri") || pkce !== wpis.challenge)
          return json(400, { error: "invalid_grant" });
        const token = randomBytes(24).toString("hex");
        tokeny.set(token, wpis.kto);
        return json(200, {
          access_token: token,
          token_type: "Bearer",
          expires_in: 3600,
          scope: "openid email profile",
        });
      }
      if (url.pathname === "/userinfo") {
        const kto = tokeny.get((req.headers.authorization ?? "").replace(/^Bearer /, ""));
        if (!kto) return json(401, { error: "invalid_token" });
        return json(200, { ...kto, email_verified: true });
      }
      return json(404, { error: "not_found" });
    });
  });
  serwer.listen(port, "127.0.0.1");
  return serwer;
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const port = Number(process.env.ATRAPA_OIDC_PORT ?? 4020);
  const powrot = process.env.ATRAPA_OIDC_POWROT ?? "http://127.0.0.1:3210/api/auth/callback/google";
  uruchom(port, powrot);
  console.log(`atrapa OIDC: http://127.0.0.1:${port} (powrót: ${powrot})`);
}

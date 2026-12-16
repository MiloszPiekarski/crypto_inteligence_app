# Obraz panelu wyników (proces web, E12b). Build z katalogu głównego repo:
#   docker build -f apps/web/Dockerfile .
# Kontekst budowania ogranicza apps/web/Dockerfile.dockerignore (główny .dockerignore
# wyklucza apps/). Wieloplatformowy: linux/arm64 (Oracle A1) i linux/amd64 (CI).
# Wynik: serwer Next.js w trybie standalone (bez pnpm i bez zależności deweloperskich).
FROM node:24.22.3-trixie-slim@sha256:4d00acb4bcc42c454c4eb801526f7ad7f772ea3bd4fd168c5cc2e384abcbb9d4 AS build
ENV NEXT_TELEMETRY_DISABLED=1 CI=true
WORKDIR /repo
# pnpm w wersji z pola packageManager (package.json); zgodność pilnuje test_workflows.py.
RUN npm install --global pnpm@12.21.0
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
COPY apps/web/package.json apps/web/package.json
COPY packages/contracts/package.json packages/contracts/package.json
RUN pnpm install --frozen-lockfile --filter "@goatcash/web..."
COPY packages/contracts packages/contracts
COPY apps/web apps/web
RUN pnpm --filter @goatcash/web build

FROM node:24.22.3-trixie-slim@sha256:4d00acb4bcc42c454c4eb801526f7ad7f772ea3bd4fd168c5cc2e384abcbb9d4 AS runtime
# npm, npx i corepack nie są potrzebne w działającym kontenerze (mniej kodu do skanowania).
# Poprawki bezpieczeństwa Debiana 13 dla podatności HIGH z obrazu bazowego (OpenSSL, zstd;
# Trivy w CI sprawdza obraz panelu także na HIGH, drugi audyt E12b, U7; glibc
# CVE-2026-136270, 10.12.2026; shadow CVE-2026-150246, 16.12.2026). Wersje przypięte
# (hadolint DL3008); gdy znikną z archiwum, budowa pada jawnie i trzeba je podbić.
RUN apt-get update \
    && apt-get install -y --no-install-recommends --only-upgrade \
        libssl3t64=3.5.10-1~deb13u1 openssl-provider-legacy=3.5.10-1~deb13u1 \
        libzstd1=1.5.7+dfsg-1+deb13u1 \
        libc6=2.41-12+deb13u6 libc-bin=2.41-12+deb13u6 \
        login.defs=1:4.17.5-0+deb13u1 passwd=1:4.17.5-0+deb13u1 \
    && rm -rf /var/lib/apt/lists/* \
    && rm -rf /usr/local/lib/node_modules /usr/local/bin/npm /usr/local/bin/npx /usr/local/bin/corepack /opt/yarn-* \
    && useradd --create-home --uid 10001 goatcash
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
WORKDIR /app
COPY --from=build --chown=goatcash:goatcash /repo/apps/web/.next/standalone ./
COPY --from=build --chown=goatcash:goatcash /repo/apps/web/.next/static ./apps/web/.next/static
COPY --from=build --chown=goatcash:goatcash /repo/apps/web/public ./apps/web/public
USER goatcash
EXPOSE 3000
# Adres API ustawia Compose (API_BASE_URL); panel pobiera dane po stronie serwera.
CMD ["node", "apps/web/server.js"]

# Lumen demo web image: production `next build` + `next start`. Synthetic lab demo only.
# Dependencies come from pnpm-lock.yaml (`--frozen-lockfile`); no secrets are baked in. The only
# values built in are public: the build label, the site URL and the API service name used by the
# server-side proxy (/api/v1 and /health are proxied to http://api:8000 inside the Compose network).
FROM node:24.22.2-trixie-slim@sha256:0820eaa85e07d0490446dd01d14707e17e6108a36988cf374899cd057eb3812d AS build
ENV PNPM_HOME=/pnpm CI=true NEXT_TELEMETRY_DISABLED=1
ENV PATH=$PNPM_HOME:$PATH
RUN npm install --global --no-audit --no-fund pnpm@10.33.4
WORKDIR /repo
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
COPY apps/web/package.json apps/web/package.json
RUN pnpm install --frozen-lockfile --filter @lumen/web...
COPY apps/web/ apps/web/
COPY scripts/sync_prototype.mjs scripts/
COPY references/mediguard-dashboard.html references/
ARG NEXT_PUBLIC_LUMEN_BUILD=demo
ARG NEXT_PUBLIC_SITE_URL=http://127.0.0.1:3020
ARG LUMEN_API_HOST=api
ENV NEXT_PUBLIC_LUMEN_BUILD=$NEXT_PUBLIC_LUMEN_BUILD \
    NEXT_PUBLIC_SITE_URL=$NEXT_PUBLIC_SITE_URL \
    LUMEN_API_HOST=$LUMEN_API_HOST
RUN node scripts/sync_prototype.mjs && pnpm --filter @lumen/web exec next build

FROM node:24.22.2-trixie-slim@sha256:0820eaa85e07d0490446dd01d14707e17e6108a36988cf374899cd057eb3812d
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
WORKDIR /repo
COPY --from=build --chown=65532:65532 /repo/node_modules node_modules
COPY --from=build --chown=65532:65532 /repo/package.json /repo/pnpm-workspace.yaml ./
COPY --from=build --chown=65532:65532 /repo/apps/web apps/web
WORKDIR /repo/apps/web
USER 65532:65532
EXPOSE 3000
CMD ["node", "node_modules/next/dist/bin/next", "start", "--hostname", "0.0.0.0", "--port", "3000"]

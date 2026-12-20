# Interface (TanStack Start) for self-hosting on EasyPanel, outside Lovable.
# Lovable ignores this file; its own build keeps targeting Cloudflare.
FROM node:22-slim AS build
WORKDIR /app
RUN npm install -g bun@1.4.4
COPY package.json bun.lock bunfig.toml ./
RUN bun install --frozen-lockfile
COPY . .
# Build a Node server instead of the default Cloudflare Worker bundle.
RUN NITRO_PRESET=node-server bun run build

FROM node:22-slim
ENV NODE_ENV=production HOST=0.0.0.0 PORT=3000
WORKDIR /app
COPY --from=build /app/.output ./.output
USER node
EXPOSE 3000
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD node -e "fetch('http://127.0.0.1:3000/').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"
CMD ["node", ".output/server/index.mjs"]

FROM node:24-slim AS build
WORKDIR /srv
ENV NEXT_TELEMETRY_DISABLED=1
RUN npm install -g pnpm@12.30.1
COPY package.json pnpm-lock.yaml pnpm-workspace.yam[l] ./
RUN pnpm install --frozen-lockfile
COPY . .
RUN pnpm build

FROM node:24-slim
WORKDIR /srv
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
COPY --from=build --chown=node /srv/.next/standalone ./
COPY --from=build --chown=node /srv/.next/static ./.next/static
COPY --from=build --chown=node /srv/public ./public
USER node
EXPOSE 3000
CMD ["node", "server.js"]

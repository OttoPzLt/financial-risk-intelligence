# Frontend Next.js en modo standalone (servidor Node minimo), usuario sin privilegios.
FROM node:22-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

FROM node:22-alpine AS build
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
ARG BACKEND_URL=http://backend:8000
ENV BACKEND_URL=$BACKEND_URL NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM node:22-alpine AS runtime
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
RUN addgroup -S fri && adduser -S fri -G fri
COPY --from=build --chown=fri:fri /app/.next/standalone ./
COPY --from=build --chown=fri:fri /app/.next/static ./.next/static
USER fri
EXPOSE 3000
CMD ["node", "server.js"]

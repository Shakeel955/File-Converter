# Frontend: Next.js standalone server.
FROM node:22-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

FROM node:22-alpine AS build
WORKDIR /app
# NEXT_PUBLIC_* values are inlined at build time.
ARG NEXT_PUBLIC_API_URL=http://localhost:8000
ARG NEXT_PUBLIC_SITE_NAME="File Converter"
ARG NEXT_PUBLIC_ADS_PROVIDER=none
ARG NEXT_PUBLIC_ADSENSE_CLIENT=
ARG NEXT_PUBLIC_AD_SLOT_RAIL=
ARG NEXT_PUBLIC_AD_SLOT_BANNER=
ARG NEXT_PUBLIC_AD_SLOT_INLINE=
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL \
    NEXT_PUBLIC_SITE_NAME=$NEXT_PUBLIC_SITE_NAME \
    NEXT_PUBLIC_ADS_PROVIDER=$NEXT_PUBLIC_ADS_PROVIDER \
    NEXT_PUBLIC_ADSENSE_CLIENT=$NEXT_PUBLIC_ADSENSE_CLIENT \
    NEXT_PUBLIC_AD_SLOT_RAIL=$NEXT_PUBLIC_AD_SLOT_RAIL \
    NEXT_PUBLIC_AD_SLOT_BANNER=$NEXT_PUBLIC_AD_SLOT_BANNER \
    NEXT_PUBLIC_AD_SLOT_INLINE=$NEXT_PUBLIC_AD_SLOT_INLINE \
    NEXT_TELEMETRY_DISABLED=1
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build

FROM node:22-alpine AS run
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
COPY --from=build --chown=node:node /app/.next/standalone ./
COPY --from=build --chown=node:node /app/.next/static ./.next/static
COPY --from=build --chown=node:node /app/public ./public
USER node
EXPOSE 3000
CMD ["node", "server.js"]

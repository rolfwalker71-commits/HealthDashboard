# Wird ausschliesslich in GitHub Actions gebaut (linux/amd64). Build-Kontext: Repository-Wurzel.
FROM node:22-alpine AS build
WORKDIR /app
COPY apps/web/package.json apps/web/package-lock.json ./
RUN npm ci
COPY apps/web ./
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.27-alpine
# Sicherheitsupdates des Basisimages (z. B. OpenSSL) einspielen; Laufzeit bleibt unprivilegiert.
USER root
RUN apk upgrade --no-cache
USER 101
COPY infrastructure/nginx/web.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=5s --retries=5 CMD wget -qO- http://127.0.0.1:8080/nginx-health || exit 1

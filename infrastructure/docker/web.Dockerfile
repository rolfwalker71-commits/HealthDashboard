# Wird ausschliesslich in GitHub Actions gebaut (linux/amd64). Build-Kontext: Repository-Wurzel.
# Phase 1: statische Platzhalterseite. Ab Phase 3 baut eine Node-Stage die React-Anwendung.
FROM nginxinc/nginx-unprivileged:1.27-alpine
# Sicherheitsupdates des Basisimages (z. B. OpenSSL) einspielen; Laufzeit bleibt unprivilegiert.
USER root
RUN apk upgrade --no-cache
USER 101
COPY infrastructure/nginx/web.conf /etc/nginx/conf.d/default.conf
COPY apps/web/public /usr/share/nginx/html
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=5s --retries=5 CMD wget -qO- http://127.0.0.1:8080/nginx-health || exit 1

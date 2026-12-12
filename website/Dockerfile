# The Kartela website (3.5) as a tiny web server, for Coolify: New resource → this repository, branch main,
# Build pack "Dockerfile", Base directory /website, port 80 (docs/WEBSITE_HOSTING.md). Free alternative: Cloudflare Pages.
FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY index.html /usr/share/nginx/html/index.html
COPY kartela.svg kartela-white.svg /usr/share/nginx/html/
EXPOSE 80
HEALTHCHECK --interval=30s --timeout=3s CMD wget -q -O /dev/null http://127.0.0.1/ || exit 1

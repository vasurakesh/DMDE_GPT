# The optional build_ca secret adds a certificate authority, for networks that inspect HTTPS.
FROM node:22-slim AS build
WORKDIR /app
COPY package.json pnpm-lock.yaml ./
RUN --mount=type=secret,id=build_ca \
    if [ -f /run/secrets/build_ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/build_ca; fi; \
    npm install --global --silent pnpm@10.28.0 && pnpm install --frozen-lockfile
COPY . .
RUN pnpm build

FROM nginxinc/nginx-unprivileged:1.30-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY security-headers.conf proxy.conf /etc/nginx/
COPY app-frame/headers.conf /etc/nginx/app-frame-headers.conf
COPY --from=build /app/dist /usr/share/nginx/html

# Compatible with the classic builder (no BuildKit-only features).
# --- Build stage: pnpm build -> dist/ ---
FROM node:24-alpine AS build
RUN npm install -g pnpm@12.14.0
WORKDIR /app
# Dependency layer: only re-run when package.json/pnpm-lock.yaml change.
COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY . .
RUN pnpm build

# --- Runtime stage: nginx static + /api proxy (hardened in TASK-27) ---
FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80

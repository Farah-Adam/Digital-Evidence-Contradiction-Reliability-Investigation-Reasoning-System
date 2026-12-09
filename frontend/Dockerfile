# DCRIS frontend - development image (Vite dev server).
FROM node:24-alpine

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci --no-fund --no-audit

COPY . .

# Vite writes its dependency cache to node_modules/.vite, so the unprivileged user owns /app.
RUN chown -R node:node /app
USER node
EXPOSE 5173

CMD ["npm", "run", "dev"]

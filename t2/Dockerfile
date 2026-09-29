FROM node:22-alpine

WORKDIR /app

COPY package.json package-lock.json* ./
RUN npm ci 2>/dev/null || npm install

COPY tsconfig.json ./
COPY src ./src

ENV NODE_ENV=production
ENV T2_PORT=8790
ENV T2_LISTEN_HOST=0.0.0.0
ENV T2_STANDBY=1

EXPOSE 8790

HEALTHCHECK --interval=15s --timeout=5s --retries=5 \
  CMD wget -q -O- http://127.0.0.1:8790/api/health || exit 1

CMD ["npx", "tsx", "src/server.ts"]

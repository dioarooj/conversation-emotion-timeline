# Study API for Conversation Emotion Timeline (Node 22, SQLite file in /data).
#   docker build -f server/Dockerfile -t emotion-timeline-api .
#   docker run -p 8787:8787 -v $PWD/data:/data -e API_TOKEN=change-me emotion-timeline-api
FROM node:22-slim AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts
COPY src src
COPY server server
RUN npx esbuild server/src/main.ts --bundle --platform=node --target=node22 --format=esm \
      --packages=external --outfile=dist-server/main.js && cp server/src/schema.sql dist-server/

FROM node:22-slim
ENV NODE_ENV=production HOST=0.0.0.0 PORT=8787 DB_PATH=/data/study.db NODE_NO_WARNINGS=1
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --omit=dev --ignore-scripts && npm cache clean --force
COPY --from=build /app/dist-server dist-server
RUN mkdir /data && chown node /data
USER node
EXPOSE 8787
HEALTHCHECK --interval=30s --timeout=3s CMD node -e "fetch('http://127.0.0.1:8787/health').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"
CMD ["node", "dist-server/main.js"]

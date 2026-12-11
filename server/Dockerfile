FROM node:22-alpine AS builder
WORKDIR /app/server
COPY server/package*.json ./
RUN npm ci
COPY server/tsconfig.json ./
COPY server/src ./src
COPY server/db ./db
RUN npm run build

FROM node:22-alpine
WORKDIR /app/server
ENV NODE_ENV=production
COPY server/package*.json ./
RUN npm ci --omit=dev
COPY --from=builder /app/server/dist ./dist
COPY server/db/schema.sql ./db/schema.sql
COPY src/generated/catalogue.generated.json ../src/generated/catalogue.generated.json
COPY public/models ../public/models
EXPOSE 4000
CMD ["node", "dist/src/index.js"]

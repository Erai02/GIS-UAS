FROM node:22-alpine
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --omit=dev
COPY server.cjs db.cjs smoke-db.cjs ./
COPY middleware ./middleware
COPY routes ./routes
COPY services ./services
COPY public ./public
COPY public-data ./public-data
ENV NODE_ENV=production
ENV WEBGIS_HOST=0.0.0.0
ENV WEBGIS_DATA_ROOT=/app/public-data
EXPOSE 3000
CMD ["node", "server.cjs"]

FROM node:20-alpine

WORKDIR /app

# Install dependencies with esbuild instead of rolldown (ARM compatible)
COPY react-fastapi-app/frontend/package.json react-fastapi-app/frontend/package-lock.json* ./
RUN npm install --legacy-peer-deps && \
    npm pkg set scripts.dev="vite --host 0.0.0.0"

# Copy source code
COPY react-fastapi-app/frontend/ .

# Expose dev server port
EXPOSE 3000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD wget --no-verbose --tries=1 --spider http://localhost:3000/ || exit 1

CMD ["npm", "run", "dev"]

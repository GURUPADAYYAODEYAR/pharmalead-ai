FROM node:22-bookworm-slim AS frontend
WORKDIR /build/frontend
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
COPY demo/ ../demo/
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY pharmalead ./pharmalead
COPY demo ./demo
COPY --from=frontend /build/frontend/dist ./frontend/dist
RUN useradd --create-home app && chown app:app /app
USER app
EXPOSE 10000
CMD ["sh", "-c", "exec uvicorn pharmalead.main:app --host 0.0.0.0 --port ${PORT:-10000}"]

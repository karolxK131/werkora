# Jeden obraz: zbudowany frontend + backend (FastAPI serwuje API i interfejs).
FROM node:22-alpine AS frontend
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
# Werkora: VITE_WERKORA=1 buduje interfejs pod /czas/ ze wspólnym logowaniem i przełącznikiem modułów.
ARG VITE_WERKORA=
ENV VITE_WERKORA=${VITE_WERKORA}
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 KADRY_NO_DOTENV=1 FRONTEND_DIST=/app/frontend/dist
WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=frontend /src/dist /app/frontend/dist
RUN useradd --system --uid 10001 kadry && mkdir -p /data/files && chown kadry /data/files
USER kadry
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health').status==200 else 1)"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2", "--proxy-headers"]

# 1) fetch icons and fonts
FROM node:22-alpine AS assets
WORKDIR /build
RUN npm init -y >/dev/null && npm install --no-audit --no-fund @mdi/svg@7 @fontsource/inter@5 @fontsource/nunito@5

# 2) turn them into the files for the web interface
FROM python:3.12-slim AS vendor
WORKDIR /srv
COPY tools/build_assets.py ./tools/
COPY iconen/ ./iconen/
COPY --from=assets /build/node_modules /node_modules
RUN python tools/build_assets.py /node_modules iconen

# 3) the app itself
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DATA_DIR=/data LANGUAGE=en
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --from=vendor /srv/app/static/vendor ./app/static/vendor
COPY app ./app
VOLUME /data
EXPOSE 8080
HEALTHCHECK --interval=60s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/api/config')"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080", "--proxy-headers"]

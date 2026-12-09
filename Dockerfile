FROM python:3.12-slim
WORKDIR /app
# yt-dlp ko YouTube ke liye JavaScript runtime (deno) chahiye
COPY --from=denoland/deno:bin /deno /usr/local/bin/deno
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
CMD ["sh", "-c", "uvicorn src.main:app --host 0.0.0.0 --port ${PORT:-8000}"]

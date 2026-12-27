# Server publik STUD. Rahasia (OPENROUTER_API_KEY, STUD_ADMIN_TOKEN, STUD_SECRET) diisi sebagai secret di
# hosting, tidak pernah di berkas ini.
FROM python:3.13-slim

RUN pip install --no-cache-dir uv \
    && useradd --create-home --uid 1000 app && mkdir -p /app /data && chown app:app /app /data
USER app
WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 UV_LINK_MODE=copy \
    CREWAI_DISABLE_TELEMETRY=true OTEL_SDK_DISABLED=true CREWAI_TRACING_ENABLED=false \
    STUD_WEB_HOST=0.0.0.0 STUD_WEB_PORT=7860 STUD_OUTPUT_DIR=/data/output STUD_CACHE_DIR=/data/cache \
    STUD_PUBLIC_QUOTA=3 STUD_PUBLIC_DAILY=15 STUD_IP_HEADER=x-forwarded-for

COPY --chown=app:app pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project --no-cache
COPY --chown=app:app src ./src
RUN uv sync --frozen --no-dev --no-cache

EXPOSE 7860
CMD ["stud-web"]

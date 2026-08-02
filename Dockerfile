FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APPLYPILOT_DIR=/data \
    TZ=Asia/Dubai

WORKDIR /app
RUN useradd --create-home --uid 10001 appuser
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-cache-dir .
USER appuser
EXPOSE 8080
HEALTHCHECK --interval=60s --timeout=10s --retries=3 CMD applypilot status >/dev/null || exit 1
CMD ["applypilot", "status"]

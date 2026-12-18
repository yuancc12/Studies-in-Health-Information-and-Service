# HealthAgent — single-container Docker image
#
# Includes: Python 3.12 · Chromium (via Playwright) · browser-use 1.0.6 · Streamlit
# Runs headless Chromium internally; the Streamlit UI streams live JPEG frames
# to the browser via the floating miniplayer.

FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DEBIAN_FRONTEND=noninteractive \
    PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright

# System deps that Chromium / Playwright need at runtime.
# Keep this list minimal — playwright install-deps covers the rest below.
RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates curl wget gnupg \
        fonts-liberation fonts-noto-cjk \
        libglib2.0-0 libnss3 libnspr4 libatk1.0-0 libatk-bridge2.0-0 \
        libcups2 libdrm2 libxkbcommon0 libxcomposite1 libxdamage1 \
        libxfixes3 libxrandr2 libgbm1 libasound2 libpango-1.0-0 \
        libcairo2 libatspi2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt ./
RUN pip install -r requirements.txt

# Install Chromium for browser-use (which depends on Playwright under the hood).
# install-deps adds any remaining OS libs playwright itself needs.
RUN python -m playwright install --with-deps chromium

# Non-root user — Chromium refuses to run as root without --no-sandbox
RUN useradd --create-home --shell /bin/bash agent \
 && chown -R agent:agent /app /opt/ms-playwright
USER agent

COPY --chown=agent:agent . .

EXPOSE 8501

# Healthcheck: Streamlit's own endpoint
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD curl -fsS http://localhost:8501/_stcore/health || exit 1

CMD ["streamlit", "run", "app.py", \
     "--server.port=8501", \
     "--server.address=0.0.0.0", \
     "--server.headless=true", \
     "--browser.gatherUsageStats=false"]

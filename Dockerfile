FROM python:3.12-slim

# Install Xvfb, noVNC, and Chromium dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    xvfb x11vnc novnc websockify procps xauth \
    fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies and Playwright Chromium
RUN pip install --no-cache-dir playwright httpx pydantic pydantic-settings \
    && playwright install --with-deps chromium

COPY src/ /app/src/
COPY pyproject.toml /app/
COPY entrypoint.sh /app/entrypoint.sh
RUN chmod +x /app/entrypoint.sh

WORKDIR /app
RUN pip install --no-cache-dir -e .

EXPOSE 6080 5900

ENTRYPOINT ["/app/entrypoint.sh"]

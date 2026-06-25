FROM python:3.12-slim

RUN pip install --no-cache-dir playwright httpx pydantic pydantic-settings \
    && playwright install --with-deps chromium

COPY src/ /app/src/
COPY pyproject.toml /app/
WORKDIR /app

RUN pip install --no-cache-dir -e .

CMD ["python", "-m", "mimo_agent", "--run"]

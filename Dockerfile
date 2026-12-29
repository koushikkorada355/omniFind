FROM python:3.12-slim

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/* \
    && git config --global --add safe.directory '*'

COPY requirements.txt .
RUN pip install --upgrade pip && \
    pip install --no-cache-dir --retries 10 --timeout 120 --prefer-binary -r requirements.txt

COPY omnifind ./omnifind
COPY app ./app

EXPOSE 8000 8001

CMD ["adk", "web", "--host", "0.0.0.0", "--port", "8000", "."]

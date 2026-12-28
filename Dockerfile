FROM python:3.12-slim

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/* \
    && git config --global --add safe.directory '*'

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY omnifind ./omnifind
COPY app ./app

EXPOSE 8000 8001

CMD ["adk", "web", "--host", "0.0.0.0", "--port", "8000", "."]

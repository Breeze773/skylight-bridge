FROM python:3.14-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    CREDENTIAL_MODE=secrets

WORKDIR /app

# Install Python dependencies
COPY requirements.txt .

RUN python -m pip install --no-cache-dir -r requirements.txt \
    && python -m pip check

# Create a non-root application user
RUN groupadd --gid 10001 skylight \
    && useradd --uid 10001 \
               --gid 10001 \
               --no-create-home \
               --shell /usr/sbin/nologin \
               skylight

# Copy application code
COPY main.py .
COPY config.py .
COPY credentials.py .
COPY skylight_client.py .
COPY actions/ ./actions/

# Run as non-root
USER 10001:10001

CMD ["python", "main.py"]
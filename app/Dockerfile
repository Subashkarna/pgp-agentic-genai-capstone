FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PORT=5000

WORKDIR /app

# Install packages first, so Docker can reuse this layer when only code changes
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy only what the app needs. The .env file is never copied.
COPY app.py .
COPY templates/ templates/

# Run as a normal user instead of root
RUN useradd --create-home appuser
USER appuser

EXPOSE 5000

# One worker only, because uploaded documents are kept in memory
CMD ["sh", "-c", "gunicorn --bind 0.0.0.0:${PORT} --workers 1 --threads 4 --timeout 180 app:app"]

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd --create-home appuser
USER appuser
EXPOSE 8000
# init-db is idempotent: creates tables, syncs role grants, ensures the admin account.
CMD ["sh", "-c", "flask --app wsgi init-db ${SEED_DEMO:+--demo} && exec gunicorn -b 0.0.0.0:8000 -w 3 wsgi:app"]

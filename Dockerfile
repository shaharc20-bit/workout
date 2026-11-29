ARG PYTHON_VERSION=3.14

FROM python:${PYTHON_VERSION}-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
WORKDIR /app
COPY app/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

FROM base AS test
COPY app/requirements-dev.txt .
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY app/ .
RUN flake8 . && python -m pytest -q

FROM base AS final
COPY app/app.py .
RUN useradd --create-home --uid 10001 appuser
USER appuser

ENV APP_PORT=5000
EXPOSE ${APP_PORT}

CMD ["sh", "-c", "gunicorn --bind 0.0.0.0:$APP_PORT --workers 1 --threads 4 --access-logfile - app:app"]
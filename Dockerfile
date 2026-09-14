FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY services ./services
RUN pip install --no-cache-dir . && useradd --create-home studio
COPY alembic.ini ./
USER studio
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn services.studio_api.main:app --host 0.0.0.0 --port 8000"]

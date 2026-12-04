FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    CITYOPS_DATA_DIR=/app/data

WORKDIR /app
COPY pyproject.toml README.md constraints.txt ./
COPY src ./src
RUN pip install -c constraints.txt ".[ui]"
COPY ui ./ui
COPY evals ./evals
COPY web ./web

# Run as a non-root user; data/ and reports/ are bind-mounted from the host.
RUN useradd --create-home app && mkdir -p data reports && chown -R app /app
USER app

EXPOSE 8000 8501
CMD ["uvicorn", "cityops.api:app", "--host", "0.0.0.0", "--port", "8000"]

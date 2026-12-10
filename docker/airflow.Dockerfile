# Airflow with the project's dependencies in their own virtualenv, so they never clash with
# Airflow's pinned packages. The project source is mounted at runtime (/opt/project).
FROM apache/airflow:3.4.0-python3.13

COPY --from=ghcr.io/astral-sh/uv:0.13.13 /uv /usr/local/bin/uv

USER root
ENV UV_PROJECT_ENVIRONMENT=/opt/lumen-venv \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /opt/lumen-build
COPY pyproject.toml uv.lock .python-version README.md ./
RUN uv sync --frozen --no-dev --no-install-project --python /usr/local/bin/python \
    && chown -R airflow:0 /opt/lumen-venv \
    && rm -rf /root/.cache

USER airflow
WORKDIR /opt/airflow

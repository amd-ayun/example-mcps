FROM python:3.14-slim
WORKDIR /app

RUN python -m venv /app/venv
ENV VIRTUAL_ENV=/app/venv PATH="/app/venv/bin:$PATH"
RUN pip install uv
COPY pyproject.toml .
RUN uv pip install -r pyproject.toml
COPY server.py .
CMD ["python", "server.py"]

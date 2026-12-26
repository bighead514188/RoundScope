FROM python:3.14-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt requirements-server.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY scout/ scout/
COPY valprep/ valprep/
COPY web/ web/
USER 10001:10001
EXPOSE 8765
CMD ["python", "-m", "scout.server", "--host", "0.0.0.0", "--db", "/data/arena.duckdb"]

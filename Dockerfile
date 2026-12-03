FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src/ ./src/
COPY tests/ ./tests/
COPY pytest.ini .
ENV PYTHONPATH=/app/src PYTHONUNBUFFERED=1
RUN mkdir -p /data
EXPOSE 8080 5020
CMD ["python", "-m", "edge_ems.main"]
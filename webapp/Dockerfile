# Same pattern as Lab 7: a small Python image, dependencies first, then the code.
FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# One gunicorn worker with 8 threads. Most of the time is spent waiting for the
# analyse function, so threads are enough. --timeout 0 leaves the time limit to Cloud Run.
CMD exec gunicorn --bind :$PORT --workers 1 --threads 8 --timeout 0 app:app

FROM python:3.11-slim
WORKDIR /etl
ENV DBT_SEND_ANONYMOUS_USAGE_STATS=false PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
CMD ["python", "scheduler.py"]

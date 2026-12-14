FROM python:3.12-slim

RUN apt-update && apt-get install -y --no-recomends ffmpeg && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN ["python", "main.py"]

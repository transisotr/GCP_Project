FROM python:3.10-slim

WORKDIR /app

COPY requirements.txt requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py app.py

# 👇 还原为最纯粹的 python 启动
CMD ["python", "app.py"]
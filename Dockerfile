FROM python:3.12-slim

WORKDIR /app

RUN mkdir instance

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .
COPY models.py .
COPY monitor.py .
COPY notification.py .
COPY lua_helpers.py .

COPY templates/ templates/
COPY static/ static/

EXPOSE 5000

CMD ["python", "app.py"]

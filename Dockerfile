FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY car_finder/ car_finder/

CMD ["python", "-m", "car_finder.main", "--loop"]

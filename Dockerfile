FROM python:3.13
LABEL maintainer="a9p9m9@gmail.com"

ENV PYTHOUNNBUFFERED=1
ENV PYTHONPATH=/app

RUN apt update && apt install -y \
    postgresql-client \
    && apt clean

WORKDIR /app

COPY requirements.txt requirements.txt
RUN pip install -r requirements.txt

COPY . .

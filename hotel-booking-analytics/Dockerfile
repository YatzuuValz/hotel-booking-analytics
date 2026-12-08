# One image for etl, producer, consumer and app, so the model is trained and
# loaded with exactly the same library versions.
FROM python:3.12-slim

ENV PYTHONPATH=/srv/project \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /srv/project

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY common ./common
COPY etl ./etl
COPY ml ./ml
COPY streaming ./streaming
COPY app ./app

EXPOSE 8501

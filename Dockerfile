FROM python:slim

WORKDIR /app

ADD masks/ .
ADD ref/ .
ADD requirements.txt .

ADD chapters.py .
ADD app.py .
ADD main.py .

RUN python3 -m venv .venv && \
    /app/.venv/bin/pip install --upgrade pip && \
    /app/.venv/bin/pip install -r requirements.txt

CMD ["/app/.venv/bin/waitress-serve", "--host", "127.0.0.1", "app:app"]

FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

RUN apt-get update && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

# Pinned base repository: pallets/click @ 8.3.3 (c06d2d0a6aee6bcc50bd8257be2a4a592f4e75d0)
RUN git clone --quiet https://github.com/pallets/click.git /app/click \
    && git -C /app/click checkout --quiet c06d2d0a6aee6bcc50bd8257be2a4a592f4e75d0 \
    && pip install --no-cache-dir -e /app/click

COPY task/chart.png /app/task/chart.png
COPY task/vs_submit.py /app/task/vs_submit.py
COPY task/answer.placeholder.json /app/answer.json
RUN printf '#!/bin/sh\nexec python /app/task/vs_submit.py "$@"\n' > /usr/local/bin/vs-submit \
    && chmod +x /usr/local/bin/vs-submit \
    && useradd --create-home --uid 1000 agent \
    && chown -R agent:agent /app

WORKDIR /app

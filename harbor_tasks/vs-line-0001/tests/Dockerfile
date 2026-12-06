FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

RUN apt-get update && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir pytest==9.0.2 iniconfig==2.3.0 pluggy==1.6.0 packaging==26.0 pytest-json-ctrf==0.6.5
# pristine copy of the base repository (fallback if the agent's checkout is unavailable)
RUN git clone --quiet https://github.com/pallets/click.git /opt/click \
    && git -C /opt/click checkout --quiet c06d2d0a6aee6bcc50bd8257be2a4a592f4e75d0

WORKDIR /tests
COPY . /tests/

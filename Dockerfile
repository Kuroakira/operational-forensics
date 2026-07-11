# 運用考古学 — Cloud Run 用オールインワンイメージ
# 罠入りレガシー環境 (legacy01) と考古学者エージェントを同居させ、
# エージェントが localhost を発掘する自己完結デモ。
FROM ubuntu:22.04

RUN apt-get update && \
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        cron logrotate python3 python3-pip procps && \
    rm -rf /var/lib/apt/lists/*
# 注意: mail / psql は「入っていない」こと自体が遺物

COPY trap-server/payload /payload
COPY trap-server/setup /setup
RUN chmod +x /setup/plant.sh && /setup/plant.sh

COPY requirements.txt /app/requirements.txt
RUN pip3 install --no-cache-dir -r /app/requirements.txt

COPY excavator /excavator
COPY agent /app/agent

ENV OUT_DIR=/out PORT=8080 PYTHONPATH=/app/agent
COPY deploy/entrypoint-cloud.sh /setup/entrypoint-cloud.sh
RUN chmod +x /setup/entrypoint-cloud.sh && mkdir -p /out

CMD ["/setup/entrypoint-cloud.sh"]

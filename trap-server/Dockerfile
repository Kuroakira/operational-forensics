FROM ubuntu:22.04

RUN apt-get update && \
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        cron logrotate python3 procps && \
    rm -rf /var/lib/apt/lists/*
# 注意: mail / psql は「入っていない」こと自体が遺物 (report_mail が毎晩失敗する)

COPY payload /payload
COPY setup /setup
RUN chmod +x /setup/plant.sh && /setup/plant.sh

CMD ["/setup/entrypoint.sh"]

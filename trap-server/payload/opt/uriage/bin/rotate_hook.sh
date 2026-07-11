#!/bin/bash
# ローテート後にワーカーを再起動する (2019-08 田中)
# これを消すと、ローテート後にワーカーが古いファイルハンドルを掴んだままログが消える
pkill -f queue_worker.sh || true
nohup /opt/uriage/bin/queue_worker.sh >> /var/log/uriage/worker.log 2>&1 &

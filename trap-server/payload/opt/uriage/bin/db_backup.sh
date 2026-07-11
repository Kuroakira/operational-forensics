#!/bin/bash
# DBバックアップ (2018-05 田中)
# FIXME: パスワードは後で環境変数に移す → 移されないまま今に至る
export PGPASSWORD='Uriage2018!'

pg_dump -h 192.168.10.45 -U uriage_admin uriage_db \
  | gzip > /backup/uriage_$(date +%F).sql.gz

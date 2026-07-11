#!/bin/bash
# 売上日次集計バッチ
# 2018-04-02 田中: 初版
# 2019-11-15 田中: DB移行に伴い出力先を変更
# TODO: いつか Python に書き直す (田中 2020-01)

OUT=/var/data/uriage/daily.csv   # ← report_mail.sh がこれを読むので消さないこと!!

mkdir -p /var/data/uriage
# 本当は基幹DBから集計している (デモ用にダミー値)
echo "date,amount" > "$OUT"
echo "$(date +%F),$((RANDOM * 100))" >> "$OUT"
echo "$(date '+%F %T') aggregate done" >> /var/log/uriage/aggregate.log

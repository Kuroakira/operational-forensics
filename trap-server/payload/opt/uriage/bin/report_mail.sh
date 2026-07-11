#!/bin/bash
# 日次レポートメール送信 (2018-04 田中)
CSV=/var/data/uriage/daily.csv

if [ ! -f "$CSV" ]; then
  echo "$(date '+%F %T') ERROR: daily.csv not found" >> /var/log/uriage/report_mail.log
  exit 1
fi

mail -s "[uriage] daily report" keiri@example.co.jp < "$CSV" \
  || echo "$(date '+%F %T') ERROR: mail command failed" >> /var/log/uriage/report_mail.log

#!/bin/bash
# /tmp 掃除 (2020-07 田中: cron ではなく systemd timer を試してみたかったらしい)
find /tmp -type f -mtime +3 -delete

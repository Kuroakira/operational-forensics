#!/usr/bin/env python3
"""E5: 依存グラフが実用量 (60+ スクリプト) で読めるかのレンダリングテスト。

合成した「よくあるバッチ群」の規模でエッジを生成し、
(a) 全体グラフ (b) キーワードフィルタ後 のノード数・エッジ数を比較する。
可読性の最終判定は人間の目視が必要 — 本スクリプトは規模の数字と .mmd の生成まで。
"""
import random
import sys

sys.path.insert(0, "/excavator")
from dig import mermaid_graph

random.seed(7)

DIRS = ["/opt/batch", "/opt/etl", "/usr/local/bin", "/home/legacy/bin"]
DATA = ["/var/data/sales", "/var/data/stock", "/var/data/export", "/tmp/work"]

edges = []
for i in range(60):
    script = f"{random.choice(DIRS)}/job_{i:02d}.sh"
    for _ in range(random.randint(1, 3)):
        f = f"{random.choice(DATA)}/file_{random.randint(0, 39):02d}.csv"
        op = random.choices(["write", "read", "delete"], weights=[5, 4, 1])[0]
        edges.append((op, script, f, 1, ""))

full, full_nodes = mermaid_graph(edges)
filtered, filt_nodes = mermaid_graph(edges, focus="/var/data/sales")

with open(sys.argv[1] + "/volume_full.mmd", "w") as f:
    f.write(full)
with open(sys.argv[1] + "/volume_filtered.mmd", "w") as f:
    f.write(filtered)

print(f"全体グラフ: {full_nodes} ノード / {len(edges)} エッジ")
print(f"フィルタ (/var/data/sales のみ): {filt_nodes} ノード")

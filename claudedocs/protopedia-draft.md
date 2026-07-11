# ProtoPedia 登録用ドラフト

フォームの各欄にそのままコピペする。「ストーリー」欄は下の区切り線の間を丸ごと貼る(Markdown 記法のまま)。

## フォーム入力値

- **作品ステータス**: 完成
- **作品タイトル**: 運用考古学エージェント — 退職者が残したサーバーを「発掘」する AI
- **作品のURL**: https://unyou-koukogaku-191628866902.asia-northeast1.run.app
- **概要** (100字以内): 退職者が残したcrontabやシェル秘伝タレ、クラウドの残骸をAIエージェントが発掘調査。2年間止まっていたゾンビジョブを根拠つきで暴き、「発掘調査報告書」にまとめる。
- **ライセンス**: 表示する (CC BY 4.0)
- **画像**: `claudedocs/assets/prod-hero.png`(メイン) / `prod-strata.png` / `prod-full.png` / `architecture.png`
- **開発素材**: Cloud Run / Gemini API / Vertex AI / Python / Flask / Docker / BigQuery / Cloud Scheduler
- **タグ**: AIエージェント、Gemini、GoogleCloud、DevOps、SRE
- **スライドモード**: OFF
- **メンバーの役割**: 企画 / 開発 / インフラ

## システム構成欄 (テキスト)

1. Cloud Run 上の罠入りレガシー環境(退職者が残した crontab・シェル群を再現)を、Gemini(Vertex AI)の考古学者エージェントが function calling で自律調査
2. 決定的な発掘コア(Python)が crontab 全ユーザー / cron.d / systemd timer / at / rc.local / logrotate を網羅収集し、syslog・アプリログと突き合わせてゾンビ・サイレント失敗を判定
3. Cloud Scheduler / Pub/Sub / BigQuery 定期クエリも同じ枠組みで発掘(購読者ゼロへの虚空 publish 等を検出)
4. 全主張に根拠(ファイル:行 / ログ行)つきの発掘調査報告書を、地層図ダッシュボードで可視化。秘密情報は LLM に渡る前にマスク

---

以下、「ストーリー」欄に貼る本文 (ここから) ⬇️
※ HTML 版。プレビューで崩れる場合はこの下の「Markdown 版 (フォールバック)」を使う

---

<div style="background:#2c241b; color:#f5eedd; padding:36px 30px; text-align:center;">
<div style="font-size:12px; letter-spacing:6px; color:#c9b998;">UNYOU-KOUKOGAKU FIELD REPORT</div>
<div style="font-family:'Hiragino Mincho ProN','Yu Mincho',serif; font-size:34px; font-weight:800; letter-spacing:6px; margin:10px 0;">運用考古学エージェント</div>
<div style="color:#e0d5bd; font-size:15px;">退職者が残したサーバーを「発掘」する AI</div>
<div style="margin-top:14px;"><span style="border:2px solid #b3402a; color:#ffb3a0; padding:4px 14px; font-size:13px; letter-spacing:3px;">発掘調査報告書を出す</span></div>
</div>

<div style="background:#f5eedd; border:1px solid #c9b998; padding:24px 26px; margin-top:14px;">
<div style="font-family:'Hiragino Mincho ProN','Yu Mincho',serif; font-size:20px; font-weight:700; border-left:6px solid #b3402a; padding-left:12px; letter-spacing:3px; color:#2c241b;">どんな課題を解くのか</div>
<p style="color:#2c241b; line-height:1.9; margin-top:14px;">退職者が残したレガシー運用環境は、どの会社にもある<b>「触れない聖域」</b>です。</p>
<ul style="color:#2c241b; line-height:2;">
<li>crontab は root・個人・<code>/etc/cron.d</code> の 3 系統に散らばっている</li>
<li>月次アーカイブはロックファイル事故で <b style="color:#b3402a;">2 年間サイレント停止</b>(cron は毎月起動しているのに)</li>
<li>レポートメールは mail コマンドが無くて毎晩失敗し続けている</li>
<li>引き継ぎメモには<b>「動いている(はず)」</b></li>
</ul>
<p style="color:#2c241b; line-height:1.9;">同じことがクラウドでも始まっています。消えた移行先を叩き続ける Cloud Scheduler、<b>購読者ゼロのトピックへ publish し続ける</b>ジョブ、退職した分析者の BigQuery 定期クエリ。</p>
</div>

<div style="background:#f5eedd; border:1px solid #c9b998; padding:24px 26px; margin-top:14px;">
<div style="font-family:'Hiragino Mincho ProN','Yu Mincho',serif; font-size:20px; font-weight:700; border-left:6px solid #b3402a; padding-left:12px; letter-spacing:3px; color:#2c241b;">何を探索するのか</div>
<p style="color:#2c241b; line-height:1.9; margin-top:14px;">探索対象は、サーバーとクラウドに散らばる<b>「勝手に動き続けている定期実行ジョブ」とその痕跡</b>です。人間が把握していなくても、cron やスケジューラは毎晩動き続けます — そこを掘ります。</p>
<table style="width:100%; border-collapse:collapse; background:#fffdf7; font-size:14px;">
<tr style="background:#ece1c8;"><th style="border:1px solid #c9b998; padding:8px; color:#2c241b; width:28%;">どこを掘るか</th><th style="border:1px solid #c9b998; padding:8px; color:#2c241b;">具体的に見るもの</th></tr>
<tr><td style="border:1px solid #c9b998; padding:8px 12px; font-weight:700; color:#2c241b;">🖥 サーバー内<br><span style="font-weight:400; font-size:12px; color:#5c5142;">定期実行の登録場所 7 箇所</span></td><td style="border:1px solid #c9b998; padding:8px 12px; color:#2c241b;">全ユーザーの crontab / /etc/cron.d / cron.daily 等 / systemd timer / at ジョブ / rc.local の常駐起動 / logrotate のフック</td></tr>
<tr><td style="border:1px solid #c9b998; padding:8px 12px; font-weight:700; color:#2c241b;">📜 実行の痕跡</td><td style="border:1px solid #c9b998; padding:8px 12px; color:#2c241b;">syslog・アプリログ・稼働中プロセス・ロックファイル・成果物 (バックアップの実体があるか) — 「設定がある」と「本当に動いている」は別物なので突き合わせる</td></tr>
<tr><td style="border:1px solid #c9b998; padding:8px 12px; font-weight:700; color:#2c241b;">📝 スクリプト本文</td><td style="border:1px solid #c9b998; padding:8px 12px; color:#2c241b;">平文の秘密情報、ファイル経由の隠れ依存 (A が書き B が読む)、引き継ぎメモとの矛盾</td></tr>
<tr><td style="border:1px solid #c9b998; padding:8px 12px; font-weight:700; color:#2c241b;">☁️ クラウド (GCP)</td><td style="border:1px solid #c9b998; padding:8px 12px; color:#2c241b;">Cloud Scheduler ジョブ / Pub/Sub トピックと購読者 / BigQuery 定期クエリ + Cloud Logging の実行履歴 — 「クラウド版 crontab」を同じ枠組みで</td></tr>
</table>
<p style="color:#2c241b; line-height:1.9; margin-top:12px;">答える問いは 4 つ。<b>何が仕込まれているか / 本当に動いているか / 静かに壊れているのはどれか / 消してよさそうなのはどれか</b>。</p>
</div>

<div style="background:#f5eedd; border:1px solid #c9b998; padding:24px 26px; margin-top:14px;">
<div style="font-family:'Hiragino Mincho ProN','Yu Mincho',serif; font-size:20px; font-weight:700; border-left:6px solid #b3402a; padding-left:12px; letter-spacing:3px; color:#2c241b;">どう発掘するのか</div>
<p style="color:#2c241b; line-height:1.9; margin-top:14px;">この環境を「遺跡」として発掘調査する AI エージェントです。</p>
<table style="width:100%; border-collapse:collapse; background:#fffdf7;">
<tr><td style="border:1px solid #c9b998; padding:10px 14px; width:34%; font-weight:700; color:#2c241b;">⛏️ 発掘チェックリスト</td><td style="border:1px solid #c9b998; padding:10px 14px; color:#2c241b;">crontab 全ユーザー / cron.d / systemd timer / at / rc.local / logrotate、そして Cloud Scheduler / Pub/Sub / BigQuery 定期クエリまで網羅走査。<b>「掘って 0 件」も記録</b></td></tr>
<tr><td style="border:1px solid #c9b998; padding:10px 14px; font-weight:700; color:#2c241b;">🧟 動的観測</td><td style="border:1px solid #c9b998; padding:10px 14px; color:#2c241b;">設定 × 実行ログの突き合わせで「ゾンビ(起動はするが実作業 2 年なし)」「虚空 publish(受け手ゼロ)」を機械判定</td></tr>
<tr><td style="border:1px solid #c9b998; padding:10px 14px; font-weight:700; color:#2c241b;">🏺 考古学者 (Gemini)</td><td style="border:1px solid #c9b998; padding:10px 14px; color:#2c241b;">未確定事項を自律調査し、「queue_worker を止めるな(理由は忘れた)」の理由を推定。引き継ぎメモと実態の矛盾を突き、移行計画を執筆</td></tr>
<tr><td style="border:1px solid #c9b998; padding:10px 14px; font-weight:700; color:#2c241b;">📜 発掘調査報告書</td><td style="border:1px solid #c9b998; padding:10px 14px; color:#2c241b;">全主張に根拠(ファイル:行 / ログ行)つき。遺物がいつ埋まったかを<b>地層図</b>で可視化</td></tr>
</table>
<p style="margin-top:16px; text-align:center;"><img src="https://raw.githubusercontent.com/Kuroakira/operational-forensics/main/claudedocs/assets/prod-strata.png" alt="地層図 — 遺物はいつ埋まったか" style="max-width:100%; border:1px solid #c9b998;"></p>
<p style="text-align:center; color:#5c5142; font-size:13px;">地層図: 深い層ほど古い遺物。色は現在の状態(緑=稼働 / 黄=注意 / 朱=要対応)</p>
</div>

<div style="background:#f5eedd; border:1px solid #c9b998; padding:24px 26px; margin-top:14px;">
<div style="font-family:'Hiragino Mincho ProN','Yu Mincho',serif; font-size:20px; font-weight:700; border-left:6px solid #b3402a; padding-left:12px; letter-spacing:3px; color:#2c241b;">「素の AI でよくない?」への実測の答え</div>
<p style="color:#2c241b; line-height:1.9; margin-top:14px;">開発初日に、同じ罠環境(遺物 12 種の採点台帳つき)を<b>素の Claude Code に一発プロンプトで調査させる対決実験</b>をやりました。</p>
<table style="width:100%; border-collapse:collapse; background:#fffdf7; font-size:14px;">
<tr style="background:#ece1c8;"><th style="border:1px solid #c9b998; padding:8px;"></th><th style="border:1px solid #c9b998; padding:8px; color:#2c241b;">素の AI (2 モデルで実測)</th><th style="border:1px solid #c9b998; padding:8px; color:#2c241b;">本エージェント</th></tr>
<tr><td style="border:1px solid #c9b998; padding:8px; font-weight:700; color:#2c241b;">発見率</td><td style="border:1px solid #c9b998; padding:8px; color:#2c241b;">11/12・10/12 — 正直、優秀</td><td style="border:1px solid #c9b998; padding:8px; color:#2f7d46; font-weight:700;">12/12</td></tr>
<tr><td style="border:1px solid #c9b998; padding:8px; font-weight:700; color:#2c241b;">秘密情報</td><td style="border:1px solid #c9b998; padding:8px; color:#b3402a;">パスワードを平文で報告書に転記</td><td style="border:1px solid #c9b998; padding:8px; color:#2f7d46; font-weight:700;">LLM に渡る前に必ずマスク</td></tr>
<tr><td style="border:1px solid #c9b998; padding:8px; font-weight:700; color:#2c241b;">見逃し</td><td style="border:1px solid #c9b998; padding:8px; color:#b3402a;">at ジョブを黙って見逃し(モデルを替えると落とす場所が変わる)</td><td style="border:1px solid #c9b998; padding:8px; color:#2f7d46; font-weight:700;">カバレッジ表で全開示</td></tr>
<tr><td style="border:1px solid #c9b998; padding:8px; font-weight:700; color:#2c241b;">再現性</td><td style="border:1px solid #c9b998; padding:8px; color:#b3402a;">毎回出力が変わる</td><td style="border:1px solid #c9b998; padding:8px; color:#2f7d46; font-weight:700;">決定的 — 台帳になる</td></tr>
</table>
<div style="text-align:center; margin:26px 0 10px; font-family:'Hiragino Mincho ProN','Yu Mincho',serif; font-size:22px; font-weight:800; letter-spacing:2px; color:#2c241b;">発見はモデル、<span style="color:#b3402a;">保証は製品。</span></div>
<p style="text-align:center; color:#5c5142; font-size:13px;">収集と主張は決定的コード(網羅・根拠引用・マスキング)、解釈と語りは Gemini。</p>
</div>

<div style="background:#f5eedd; border:1px solid #c9b998; padding:24px 26px; margin-top:14px;">
<div style="font-family:'Hiragino Mincho ProN','Yu Mincho',serif; font-size:20px; font-weight:700; border-left:6px solid #b3402a; padding-left:12px; letter-spacing:3px; color:#2c241b;">アーキテクチャ</div>
<p style="margin-top:16px; text-align:center;"><img src="https://raw.githubusercontent.com/Kuroakira/operational-forensics/main/claudedocs/assets/architecture.png" alt="アーキテクチャ" style="max-width:100%; border:1px solid #c9b998;"></p>
<ul style="color:#2c241b; line-height:2;">
<li><b>Cloud Run</b>: 罠環境 + エージェント同居のオールインワンコンテナ(URL を開くだけで安全に試せる)</li>
<li><b>Vertex AI Gemini</b>: function calling による自律調査ループ(どのファイルを読み、何回掘るかはモデルの判断)</li>
<li><b>安全設計</b>: シェルは read-only 許可リスト制。エージェントは対象環境を変更できない</li>
</ul>
</div>

<div style="background:#2c241b; color:#f5eedd; padding:26px 30px; margin-top:14px;">
<div style="font-size:12px; letter-spacing:5px; color:#c9b998; text-align:center;">WOW</div>
<p style="line-height:2; margin-top:10px;">この作品は、<b>素の Claude Code との対決で負けた</b>ところから始まりました。彼は 12 遺物中 11 個も見つけた。でもそのとき<span style="color:#ffb3a0;">パスワードを平文で貼り、at ジョブを黙って見逃した</span>。「発見はモデル、保証は製品」— この一行に実測で辿り着いたことが、いちばんの見どころです。</p>
<p style="text-align:center; margin-top:14px;"><a href="https://unyou-koukogaku-191628866902.asia-northeast1.run.app" style="color:#f5eedd; background:#b3402a; padding:8px 22px; text-decoration:none; letter-spacing:2px;">⛏️ 発掘調査を体験する</a>　<a href="https://github.com/Kuroakira/operational-forensics" style="color:#c9b998;">GitHub</a></p>
</div>

---

⬆️ HTML 版ここまで。以下は Markdown 版 (フォールバック) ⬇️

---

## どんな課題を解くのか

退職者が残したレガシー運用環境は、どの会社にもある「触れない聖域」です。

- crontab は root・個人・`/etc/cron.d` の 3 系統に散らばっている
- 月次アーカイブはロックファイル事故で **2 年間サイレント停止**(cron は毎月起動しているのに)
- レポートメールは `mail` コマンドが無くて毎晩失敗し続けている
- 引き継ぎメモには「動いている(はず)」

同じことがクラウドでも始まっています。消えた移行先を叩き続ける Cloud Scheduler、**購読者ゼロのトピックへ publish し続ける**ジョブ、退職した分析者の BigQuery 定期クエリ。

## 何を作ったのか

**運用考古学エージェント** — この環境を「遺跡」として発掘調査する AI エージェントです。

1. **発掘チェックリスト**: 全ユーザーの crontab / cron.d / systemd timer / at / rc.local / logrotate フック、そして Cloud Scheduler / Pub/Sub / BigQuery 定期クエリまで網羅的に走査。「掘って 0 件」もカバレッジ表に記録します
2. **動的観測**: 設定 × 実行ログの突き合わせで「🧟 ゾンビ(起動はするが実作業 2 年なし)」「🕳️ 虚空 publish(受け手ゼロ)」を機械判定します
3. **考古学者エージェント (Gemini)**: 台帳の未確定事項を自律的に追加調査し、「queue_worker を止めるな(理由は忘れた)」の理由を推定、引き継ぎメモと実態の矛盾を突き、移行計画を執筆します
4. **発掘調査報告書**: 全主張に根拠(ファイル:行 / ログ行)つき。遺物がいつ埋まったかを示す**地層図**で可視化します

## 技術的こだわり: 「素の AI アシスタントでよくない?」への実測の答え

開発初日に、同じ罠環境(遺物 12 種を仕込んだ採点台帳つき)を**素の Claude Code に一発プロンプトで調査させる対決実験**をやりました。

- 発見率は **11/12** — 正直、優秀でした
- しかし**パスワードを平文で報告書に転記**しました
- **at ジョブを黙って見逃し**、見逃した事実は出力から分かりませんでした
- モデルを替えると(Opus)今度は systemd timer を落とし、**落とす場所が毎回変わる**ことも分かりました

この実測から役割分担を決めました。**収集と主張は決定的コード**(網羅・根拠引用・秘密マスキングを保証)、**解釈と語りは Gemini**(未解明の理由の推定、移行計画の執筆)。発見はモデルの実力、保証は製品の仕事です。

## 安全設計

- エージェントのシェルは read-only 許可リスト制。何があっても対象環境を変更できません
- 秘密情報(パスワード・Webhook)は **LLM に渡る前に**決定的にマスクされます
- 根拠を示せない記述は「未確定事項」に隔離され、事実と混ざりません

## 使い方

デモ URL を開いて「発掘調査を開始する」を押すだけ。約 3〜5 分、エージェントの調査過程が発掘日誌としてリアルタイムに流れ、完了すると地層図つきの報告書が現れます。

GitHub: https://github.com/Kuroakira/operational-forensics

---

**Wow**: 素の Claude Code との対決で負けた(11/12 も見つけられた)ところから、この作品は始まりました。でもそのとき彼はパスワードを平文で貼り、at ジョブを黙って見逃した。「発見はモデル、保証は製品」— この一行に実測で辿り着いたことが、いちばんの見どころです。

---

⬆️ (ここまで) ストーリー欄

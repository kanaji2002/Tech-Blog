# tech-blog-notifier

企業テックブログの新着から、関心トピック（バックエンド / テスト / AI開発 / アーキテクチャ / データベース / CI/CD）に合う記事だけをDiscordに通知します。GitHub Actionsで3時間ごとに動きます。

## セットアップ
1. **Discord**: 通知したいチャンネルの「チャンネルの編集 → 連携サービス → ウェブフック」でURLを発行する
2. **Gemini APIキー（任意）**: Google AI Studioで発行する。なくてもキーワード判定で動く
3. **GitHub**: publicリポジトリを作り、このフォルダの中身をpushする（隠しフォルダ `.github` も忘れずに）
4. **Secrets**: `Settings → Secrets and variables → Actions` に登録する
   - `DISCORD_WEBHOOK_URL`（必須）
   - `GEMINI_API_KEY`（任意）
5. **動作確認**: `Actions → notify → Run workflow`
   - まず `check` で、各サイトを取得できるか見る
   - 次に `notify` で実行し、Discordに「監視を開始しました」と届けば完了

初回は今ある記事を既読にするだけで、記事の通知は次の新着からです。Webhook URLは誰でも投稿できる鍵なので、コードに直接書かないでください。

`test` で実行すると、最新記事3件を判定してDiscordにテスト送信します（既読の記録は変わりません）。

## 調整
- `sources.yaml`: ブログの追加・停止
- `config.yaml`: トピック、通知する最低スコア（`min_score`）、使用モデル

## 停止中のサイト
- **Uber**: 自動取得がサイト側で拒否された
- **Qwen**: 旧RSSは2025年9月で更新停止。現在のサイトは記事一覧をJavaScriptで表示しており、RSSも見つからない

`check` は停止中のサイトも試しますが、失敗しても結果には影響しません。使えるRSSが見つかったら `url` を差し替え、`enabled: false` を消してください。

## 手元で実行
```
pip install -r requirements.txt pytest
python -m pytest
python notifier.py --check
```

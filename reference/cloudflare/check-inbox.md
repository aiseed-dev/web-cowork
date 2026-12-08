# お問い合わせの確認方法

## PCのClaudeで確認する

Claude（Claude Code、Claude Desktop、claude.ai）に以下のように聞くだけです。

### 未読の問い合わせを確認
```
R2バケット contact-inbox の未読の問い合わせを確認して。
Cloudflare Account ID: xxxxxxxxxx
API Token: xxxxxxxxxx
```

### 返信文を作成
```
この問い合わせに丁寧な返信を書いて:
- 名前: 山田太郎
- 種別: ご予約
- 内容: いちご狩りの予約をしたいです。4月5日の午前中、大人2名子供1名で可能でしょうか？
```

### 一括確認（Claude Code の場合）
```bash
# R2 から全ファイルを取得
curl -H "Authorization: Bearer $CF_TOKEN" \
  "https://api.cloudflare.com/client/v4/accounts/$CF_ACCOUNT/r2/buckets/contact-inbox/objects" \
  | jq '.result.objects[].key'
```

## 保存されるJSONの形式

```json
{
  "timestamp": "2026-04-01T10:30:00.000Z",
  "ip": "xxx.xxx.xxx.xxx",
  "fields": {
    "name": "山田太郎",
    "email": "yamada@example.com",
    "phone": "090-1234-5678",
    "category": "ご予約",
    "message": "いちご狩りの予約をしたいです..."
  },
  "status": "unread",
  "site_url": "https://example-farm.com"
}
```

## Workers のデプロイ手順

1. Cloudflare の wrangler CLI をインストール
```bash
npm install -g wrangler
wrangler login
```

2. wrangler.toml を作成（workers/ ディレクトリ内）
```toml
name = "contact-worker"
main = "contact-worker.js"
compatibility_date = "2025-01-01"

[[r2_buckets]]
binding = "INBOX"
bucket_name = "contact-inbox"
```

3. デプロイ
```bash
cd workers/
wrangler deploy
```

4. 表示された Worker URL を site_data.json の contact_form.worker_url に設定

## コスト

- Cloudflare Workers: 無料枠で1日10万リクエスト
- Cloudflare R2: 無料枠で10GB + 月100万回の読み取り
- 通常の問い合わせフォームであれば完全無料で運用可能

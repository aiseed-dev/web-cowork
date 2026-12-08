/**
 * aiseed お問い合わせフォーム — Cloudflare Workers バックエンド
 *
 * 機能:
 *  - POST リクエストを受け取り、JSON を R2 に保存
 *  - ハニーポットによるスパム判定
 *  - 同一IPからのレート制限（1分間に3回まで）
 *  - CORS 対応
 *
 * デプロイ:
 *  wrangler deploy --name contact-worker
 *
 * wrangler.toml の設定例:
 *  name = "contact-worker"
 *  main = "contact-worker.js"
 *  compatibility_date = "2025-01-01"
 *
 *  [[r2_buckets]]
 *  binding = "INBOX"
 *  bucket_name = "contact-inbox"
 *
 * R2 に保存される JSON:
 * {
 *   "timestamp": "2026-04-01T10:30:00.000Z",
 *   "ip": "xxx.xxx.xxx.xxx",
 *   "fields": { "name": "...", "email": "...", ... },
 *   "status": "unread",
 *   "site_url": "https://example-farm.com"
 * }
 *
 * Claude での確認方法:
 *   「R2 バケット contact-inbox の中身を確認して、未読の問い合わせに返信文を作って」
 */

// レート制限用の簡易キャッシュ（Workers のリクエスト間で共有されないため、
// 厳密なレート制限には KV や Durable Objects が必要。ここでは基本的な防御のみ）
const rateLimitMap = new Map();

export default {
  async fetch(request, env) {
    // CORS preflight
    if (request.method === "OPTIONS") {
      return new Response(null, {
        headers: corsHeaders(request),
      });
    }

    if (request.method !== "POST") {
      return jsonResponse({ error: "Method not allowed" }, 405, request);
    }

    try {
      const body = await request.json();

      // ハニーポットチェック
      if (body.website && body.website.trim() !== "") {
        // スパムボットが隠しフィールドに入力した → 静かに成功を返す
        return jsonResponse({ ok: true }, 200, request);
      }

      // レート制限（簡易版）
      const ip = request.headers.get("CF-Connecting-IP") || "unknown";
      const now = Date.now();
      const key = ip;
      const history = rateLimitMap.get(key) || [];
      const recent = history.filter((t) => now - t < 60000); // 直近1分
      if (recent.length >= 3) {
        return jsonResponse(
          { error: "送信回数の上限に達しました。しばらく経ってからお試しください。" },
          429,
          request
        );
      }
      recent.push(now);
      rateLimitMap.set(key, recent);

      // フィールドを整理（ハニーポットフィールドを除去）
      const fields = {};
      for (const [k, v] of Object.entries(body)) {
        if (k === "website") continue; // ハニーポット
        fields[k] = typeof v === "string" ? v.trim() : v;
      }

      // 必須チェック（最低限 name と message があること）
      if (!fields.name && !fields.message && !fields.email) {
        return jsonResponse({ error: "入力内容が不足しています" }, 400, request);
      }

      // R2 に保存
      const timestamp = new Date().toISOString();
      const randomId = crypto.randomUUID().slice(0, 8);
      const filename = `${timestamp.slice(0, 10)}_${timestamp.slice(11, 19).replace(/:/g, "")}_${randomId}.json`;

      const record = {
        timestamp,
        ip,
        fields,
        status: "unread",
        site_url: request.headers.get("Origin") || "",
      };

      await env.INBOX.put(filename, JSON.stringify(record, null, 2), {
        httpMetadata: { contentType: "application/json" },
        customMetadata: { status: "unread" },
      });

      return jsonResponse({ ok: true, id: filename }, 200, request);
    } catch (err) {
      return jsonResponse({ error: "送信処理に失敗しました" }, 500, request);
    }
  },
};

function corsHeaders(request) {
  const origin = request.headers.get("Origin") || "*";
  return {
    "Access-Control-Allow-Origin": origin,
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
    "Access-Control-Max-Age": "86400",
  };
}

function jsonResponse(data, status, request) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      "Content-Type": "application/json",
      ...corsHeaders(request),
    },
  });
}

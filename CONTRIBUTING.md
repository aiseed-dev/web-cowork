# コントリビューションガイド

aiseed web creator への貢献を歓迎します！

## 開発環境のセットアップ

```bash
git clone https://github.com/YOUR_USERNAME/aiseed-web-creator.git
cd aiseed-web-creator
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## テンプレートの追加

最も簡単な貢献方法は、新しいテンプレートを作ることです。

1. `templates/` 内の既存JSONをコピー
2. `template_id`, `template_name`, `icon` を変更
3. `data_sections` をドメインに合わせて編集
4. `system_prompt_context` にデザイン指示を記述
5. PR を送ってください

## Issue / Pull Request

- バグ報告: 再現手順と環境情報（OS、Pythonバージョン）を記載してください
- 機能提案: Issue で議論してからPRを送るとスムーズです
- PR: `main` ブランチに対して作成してください

## コーディング規約

- Python 3.10+
- 日本語コメント可
- テンプレートJSONは `templates/` に配置

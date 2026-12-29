# LemonMilk 公式ブログ (`lm-blog`)

超軽量・静的サイト構成の LemonMilk 公式ブログです（Astro + TypeScript + Content Collections + Cloudflare Pages）。

## ディレクトリ構成

- `src/assets/lm-logo.jpeg` — ヘッダー／ファビコン用ロゴ（`public/` は不使用）
- `src/assets/images/{記事連番}/` — 記事ごとの画像配置先（Astro がビルド時に WebP 最適化）
- `src/content/posts/` — Markdown 記事（Content Collections 管理）
- `scripts/prep_images.py` — 画像前処理スクリプト（HEIC→JPG変換・GPS含むExif完全削除・長辺2000pxリサイズ）

## よく使うコマンド

### 1. 画像の前処理

```powershell
python scripts/prep_images.py src/assets/images/001
```

（初回のみ `python -m pip install -r scripts/requirements.txt` を実行）

### 2. ローカル開発サーバー

```powershell
npm run dev
```

### 3. 本番ビルド確認

```powershell
npm run build
```

## GitHub 連携・公開

`main` ブランチへプッシュすると、Cloudflare Pages が自動でビルド・公開します。

- Framework preset: `Astro`
- Build command: `npm run build`
- Output directory: `dist`

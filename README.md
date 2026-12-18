# PulseWire Global News

Production static news site: USA first, plus Canada, Australia, Japan, China.
Python stdlib generator — no dependencies, no JS-required content.

## Build locally
```sh
python3 build.py          # writes dist/
python3 -m http.server 8000 --directory dist
```

## Deploy on Vercel (exact steps)
1. Push this folder to a GitHub repo (e.g. `zobaerio/pulsewire-global-news`).
2. Vercel dashboard → **Add New → Project** → import the repo.
3. Framework preset: **Other**. Build command and output directory are read
   from `vercel.json` (`python3 build.py` → `dist`). Click **Deploy**.
4. Live URL will be `https://pulsewire-global-news.vercel.app` (if that name
   is taken, Vercel assigns another — then update `base_url` in
   `config.json` to the real URL and redeploy so canonicals, sitemaps,
   Open Graph and JSON-LD match).
5. Custom domain later: Vercel → Project → Settings → Domains, then update
   `base_url` in `config.json` and rebuild.
6. Google Search Console: add the property, verify, submit
   `https://<domain>/sitemap.xml` and `https://<domain>/news-sitemap.xml`.
   Also import into Bing Webmaster Tools.
7. Ads: follow `ADS-SETUP.md`.

## Hourly update workflow (the automation)
1. Check Google Trends (US, CA, AU, JP, CN) + reputable news sources.
2. Append verified stories to `data/articles.json` (newest first is fine —
   the generator sorts by `published`). Every story needs: slug, title, dek,
   category, country, tags, published (ISO with -05:00 ET offset),
   source_name, source_url, image (file in `assets/img/`), alt, caption,
   credit_url, keywords, key_points, why, body (original words only).
3. Update the `trending` list with Google Trends buckets (e.g. "500K+").
4. Run `python3 build.py`, commit, push — Vercel auto-deploys.
5. Publish strongest stories at U.S.-active times (7 AM, 9 AM, 12 PM,
   3 PM, 6 PM, 9 PM ET); breaking verified stories sooner.

## SEO built in
Per-page title/meta/canonical, Open Graph + Twitter cards, JSON-LD @graph
(NewsMediaOrganization, WebSite+SearchAction, NewsArticle, BreadcrumbList,
FAQPage), robots.txt with AI-crawler rules, sitemap.xml with images,
news-sitemap.xml (last 2 days), rss.xml, llms.txt, semantic HTML, one H1
per page, lazy-loaded responsive images with width/height, internal linking.

## Honesty rules
No copied text, no invented facts/quotes/numbers/views, file photos labelled
and credited, ads labelled, no fake AdSense/analytics IDs. Config lives in
`config.json` (base_url, adsense_client_id, analytics, verifications).

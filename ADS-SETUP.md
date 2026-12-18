# PulseWire Global — Google AdSense setup

Ad slots are already built into every page (leaderboard under the masthead,
in-article, trending rail, in-feed). Until a publisher ID is configured they
show an honest house placeholder ("Advertise with PulseWire") — never fake ads.

## Exact steps for Zobaer
1. Deploy the site on Vercel first (see README.md) and confirm the live URL.
2. Go to Google AdSense (adsense.google.com) and sign up / sign in with the
   Google account that should receive payments.
3. In AdSense: **Sites → Add site** → enter the live domain
   (e.g. `pulsewire-global-news.vercel.app`, or the custom domain later).
4. AdSense gives a verification snippet / ads.txt line. Two options:
   - Easiest: copy your publisher ID (`ca-pub-XXXXXXXXXXXXXXXX`).
   - Open `config.json`, set `"adsense_client_id": "ca-pub-XXXXXXXXXXXXXXXX"`.
   - Rebuild (`python3 build.py`) and redeploy. The generator automatically
     injects the AdSense script in every page head (this is also the site
     verification code) and writes the correct `ads.txt` line:
     `google.com, pub-XXXXXXXXXXXXXXXX, DIRECT, f08c47fec0942fa0`
5. In AdSense, request review. Approval can take days to a few weeks and
   needs enough original content, About/Privacy/Contact pages (already built)
   and a working navigation — all present.
6. After approval: **Ads → By ad unit → Display ads** — create units for
   leaderboard, in-article, rail and in-feed, then paste each unit's slot ID
   into `config.json` under `adsense_slots`. Rebuild + redeploy.
   (If slot IDs are left empty but the client ID is set, responsive auto
   units are served instead.)
7. Verify live: open `/ads.txt` on the domain, check AdSense shows the site
   as Ready, and confirm slots are labelled "Advertisement".

## Rules that protect the account
- Never click your own ads, never ask others to click.
- Keep the Privacy Policy AdSense/cookies disclosure (already included).
- Custom domain later: add the domain in AdSense too and update
  `base_url` in `config.json`, then rebuild so canonicals/sitemaps match.
- Google News / Discover: submit `sitemap.xml` and `news-sitemap.xml` in
  Google Search Console after deploy.

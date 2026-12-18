#!/usr/bin/env python3
"""PulseWire Global static site generator (Python stdlib only).
Edit data/articles.json, run: python3 build.py  -> dist/ ready for Vercel.
"""
import json, os, shutil, html, re, base64
from datetime import datetime, timezone, timedelta
from email.utils import format_datetime
from xml.sax.saxutils import escape as xesc

ROOT = os.path.dirname(os.path.abspath(__file__))
DIST = os.path.join(ROOT, "dist")
cfg = json.load(open(os.path.join(ROOT, "config.json")))
data = json.load(open(os.path.join(ROOT, "data/articles.json")))
ART = sorted(data["articles"], key=lambda a: a["published"], reverse=True)
TRENDING = data.get("trending", [])
BASE = cfg["base_url"].rstrip("/")
SITE = cfg["site_name"]
CATEGORIES = ["Top Stories","USA","Canada","Australia","Japan","China","Tech","Business","Sports","Entertainment","Local","Weather"]
COUNTRIES = ["USA","Canada","Australia","Japan","China","Global"]

def slugify(s): return re.sub(r"[^a-z0-9]+","-",s.lower()).strip("-")
def esc(s): return html.escape(str(s), quote=True)
def dt(a): return datetime.fromisoformat(a["published"])
def fmt_date(a): return dt(a).strftime("%B %d, %Y")
def fmt_time(a): return dt(a).strftime("%I:%M %p ET").lstrip("0")
def art_url(a): return f"/news/{a['slug']}/"
def img_url(a): return f"/assets/img/{a['image']}"
# image dimensions from files if PIL present else default
DIMS={}
try:
    from PIL import Image
    for f in os.listdir(os.path.join(ROOT,"assets/img")):
        with Image.open(os.path.join(ROOT,"assets/img",f)) as im: DIMS[f]=im.size
except Exception:
    pass
def dims(a): return DIMS.get(a["image"],(1200,675))

ADS_ID = cfg.get("adsense_client_id","").strip()
ADST = cfg.get("adsterra") or {}
def adsterra_slot(name, label="Advertisement"):
    if not cfg.get("show_adsterra") or not ADST: return ""
    if name == "leaderboard":
        code = (f"<script>atOptions={{'key':'{ADST['banner_728_key']}','format':'iframe','height':90,'width':728,'params':{{}}}};</script>"
                f'<script data-cfasync="false" src="{ADST["banner_728_src"]}"></script>')
        return f'<aside class="ad ad-leaderboard ad-wide" aria-label="Advertisement"><span class="ad-label">{label}</span>{code}</aside>'
    if name in ("rail", "in_article"):
        code = (f"<script>atOptions={{'key':'{ADST['banner_300_key']}','format':'iframe','height':250,'width':300,'params':{{}}}};</script>"
                f'<script data-cfasync="false" src="{ADST["banner_300_src"]}"></script>')
        return f'<aside class="ad ad-{name}" aria-label="Advertisement"><span class="ad-label">{label}</span>{code}</aside>'
    if name == "in_feed":
        code = (f'<script async fetchpriority="high" data-cfasync="false" src="{ADST["native"]}"></script>'
                f'<div id="{ADST["native_container"]}"></div>')
        return f'<aside class="ad ad-in_feed" aria-label="Advertisement"><span class="ad-label">{label}</span>{code}</aside>'
    return ""
def social_bar():
    if not cfg.get("show_adsterra") or not ADST.get("social_bar"): return ""
    return f'<script data-cfasync="false" src="{ADST["social_bar"]}"></script>'
def ad_slot(name, label="Advertisement"):
    a = adsterra_slot(name, label)
    if a: return a
    if not cfg.get("show_ads", False): return ""  # AdSense: owner said later, when site is complete
    slot_id = (cfg.get("adsense_slots") or {}).get(name,"")
    if ADS_ID and slot_id:
        return (f'<aside class="ad ad-{name}" aria-label="Advertisement"><span class="ad-label">{label}</span>'
                f'<ins class="adsbygoogle" style="display:block" data-ad-client="{esc(ADS_ID)}" data-ad-slot="{esc(slot_id)}" '
                f'data-ad-format="auto" data-full-width-responsive="true"></ins>'
                f'<script>(adsbygoogle=window.adsbygoogle||[]).push({{}});</script></aside>')
    if ADS_ID:
        return (f'<aside class="ad ad-{name}" aria-label="Advertisement"><span class="ad-label">{label}</span>'
                f'<ins class="adsbygoogle" style="display:block" data-ad-client="{esc(ADS_ID)}" '
                f'data-ad-format="auto" data-full-width-responsive="true"></ins>'
                f'<script>(adsbygoogle=window.adsbygoogle||[]).push({{}});</script></aside>')
    return (f'<aside class="ad ad-house ad-{name}" aria-label="Advertisement"><span class="ad-label">{label}</span>'
            f'<a class="house-ad" href="/contact/"><strong>Advertise with PulseWire</strong>'
            f'<span>Reach readers in the USA, Canada, Australia, Japan and China.</span></a></aside>')

def jsonld(objs):
    return '<script type="application/ld+json">' + json.dumps({"@context":"https://schema.org","@graph":objs},ensure_ascii=False) + "</script>"

ORG = {"@type":"NewsMediaOrganization","@id":BASE+"/#organization","name":SITE,"url":BASE+"/",
       "slogan":cfg["tagline"],"logo":{"@type":"ImageObject","url":BASE+"/assets/img/og-default.jpg"},
       "publishingPrinciples":BASE+"/editorial-policy/","correctionsPolicy":BASE+"/corrections/",
       "areaServed":["US","CA","AU","JP","CN"]}
WEBSITE = {"@type":"WebSite","@id":BASE+"/#website","url":BASE+"/","name":SITE,"publisher":{"@id":BASE+"/#organization"},
           "inLanguage":"en-US","potentialAction":{"@type":"SearchAction","target":{"@type":"EntryPoint","urlTemplate":BASE+"/search/?q={search_term_string}"},"query-input":"required name=search_term_string"}}

def head(title, desc, path, image="/assets/img/og-default.jpg", typ="website", extra_ld=None, noindex=False, keywords=""):
    url = BASE + path
    ld = [ORG, WEBSITE] + (extra_ld or [])
    ads = (f'<meta name="google-adsense-account" content="{esc(ADS_ID)}">'
           + (f'<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={esc(ADS_ID)}" crossorigin="anonymous"></script>' if cfg.get("show_ads") else "")) if ADS_ID else ""
    ga = ""
    if cfg.get("google_analytics_id"):
        gid = esc(cfg["google_analytics_id"])
        ga = f'<script async src="https://www.googletagmanager.com/gtag/js?id={gid}"></script><script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments)}}gtag("js",new Date());gtag("config","{gid}");</script>'
    ver = ""
    if cfg.get("search_console_verification"): ver += f'<meta name="google-site-verification" content="{esc(cfg["search_console_verification"])}">'
    if cfg.get("bing_verification"): ver += f'<meta name="msvalidate.01" content="{esc(cfg["bing_verification"])}">'
    return f"""<!DOCTYPE html>
<html lang="en-US">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
{('<meta name="keywords" content="'+esc(keywords)+'">') if keywords else ''}
<meta name="robots" content="{'noindex,follow' if noindex else 'index,follow,max-image-preview:large,max-snippet:-1'}">
<link rel="canonical" href="{esc(url)}">
<link rel="alternate" hreflang="en-us" href="{esc(url)}">
<link rel="alternate" hreflang="x-default" href="{esc(url)}">
<link rel="alternate" type="application/rss+xml" title="{esc(SITE)} RSS" href="/rss.xml">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<meta property="og:type" content="{typ}">
<meta property="og:site_name" content="{esc(SITE)}">
<meta property="og:locale" content="en_US">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{esc(url)}">
<meta property="og:image" content="{esc(BASE+image)}">
<meta property="og:image:alt" content="{esc(title)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(desc)}">
<meta name="twitter:image" content="{esc(BASE+image)}">
{ver}{ads}{ga}
<link rel="stylesheet" href="/assets/style.css">
{jsonld(ld)}
</head>"""

def header(active=""):
    nav = "".join(f'<a href="/category/{slugify(c)}/"{" class=active" if c==active else ""}>{esc(c)}</a>' for c in CATEGORIES)
    countries = "".join(f'<a href="/country/{slugify(c)}/">{esc(c)}</a>' for c in COUNTRIES)
    ticker = " &nbsp;•&nbsp; ".join(f'<a href="{art_url(a)}">{esc(a["title"])}</a>' for a in ART[:8])
    return f"""<body>
<a class="skip" href="#main">Skip to content</a>
<div class="topbar"><div class="wrap topbar-in">
<span id="et-clock" aria-label="Eastern Time">Eastern Time</span>
<span class="topbar-note">Updated hourly from Google Trends</span>
<nav class="countries" aria-label="Editions">{countries}</nav>
<button id="theme-btn" type="button" aria-label="Toggle dark mode">Dark</button>
</div></div>
<header class="masthead"><div class="wrap">
<a class="brand" href="/" aria-label="{esc(SITE)} home"><span class="brand-mark">PW</span><span class="brand-name">PulseWire <em>Global</em></span></a>
<p class="tagline">{esc(cfg['tagline'])}</p>
<form class="search" action="/search/" method="get" role="search"><label class="sr" for="q">Search news</label><input id="q" name="q" type="search" placeholder="Search news, topics, places"><button type="submit">Search</button></form>
</div></header>
<nav class="mainnav" aria-label="Categories"><div class="wrap nav-in">{nav}<a href="/e-paper/">E-Paper</a><a href="/saved/">Saved</a></div></nav>
<div class="ticker" aria-label="Breaking news"><div class="wrap ticker-in"><strong>Latest</strong><div class="ticker-track">{ticker}</div></div></div>
<div class="wrap">{ad_slot('leaderboard')}</div>
"""

def footer():
    cats = "".join(f'<li><a href="/category/{slugify(c)}/">{esc(c)} news</a></li>' for c in CATEGORIES)
    return f"""<footer class="site-footer"><div class="wrap foot-grid">
<div><p class="foot-brand">{esc(SITE)}</p><p>{esc(cfg['tagline'])} AI-written from named sources, rewritten in original words and linked for verification. No invented quotes, numbers or photos.</p></div>
<nav aria-label="Sections"><h2>Sections</h2><ul>{cats}</ul></nav>
<nav aria-label="About PulseWire"><h2>About</h2><ul>
<li><a href="/about/">About us</a></li><li><a href="/editorial-policy/">Editorial policy</a></li>
<li><a href="/corrections/">Corrections</a></li><li><a href="/faq/">FAQ</a></li>
<li><a href="/privacy-policy/">Privacy policy</a></li><li><a href="/terms/">Terms</a></li>
<li><a href="/contact/">Contact</a></li><li><a href="/rss.xml">RSS feed</a></li></ul></nav>
<div><h2>Morning briefing</h2><p>Get the top U.S. stories in one short email. Signup is stored on this device until our mailing service launches — we will not pretend an email was sent.</p>
<form id="newsletter"><label class="sr" for="nl-email">Email address</label><input id="nl-email" type="email" required placeholder="you@example.com"><button type="submit">Sign up</button><p id="nl-msg" role="status"></p></form></div>
</div><div class="wrap foot-base"><p>© 2026 {esc(SITE)}. All rights reserved. File photos are labelled and credited; they illustrate stories and are not presented as photos of the event itself.</p></div></footer>
<script src="/assets/app.js" defer></script>{social_bar()}
</body></html>"""

def card(a, eager=False):
    w,h = dims(a)
    return f"""<article class="card">
<a class="card-img" href="{art_url(a)}"><img src="{img_url(a)}" alt="{esc(a['alt'])}" width="{w}" height="{h}" loading="{'eager' if eager else 'lazy'}" decoding="async"></a>
<div class="card-body"><p class="kicker"><a href="/category/{slugify(a['category'])}/">{esc(a['category'])}</a> · {esc(a['country'])}</p>
<h3><a href="{art_url(a)}">{esc(a['title'])}</a></h3><p>{esc(a['dek'])}</p>
<p class="meta"><time datetime="{esc(a['published'])}">{fmt_date(a)} · {fmt_time(a)}</time> · Source: {esc(a['source_name'])}</p></div></article>"""

def trending_rail():
    items = "".join(f'<li><span class="trend-term">{esc(t["term"])}</span><span class="trend-meta">{esc(t["geo"])} · {esc(t["bucket"])} searches</span></li>' for t in TRENDING)
    return f"""<aside class="rail" aria-label="Trending on Google"><h2>Trending on Google</h2>
<p class="rail-note">Google Trends volume buckets, checked hourly. Buckets are ranges, not exact counts.</p><ol class="trends">{items}</ol>
{ad_slot('rail')}
<div class="newsplan"><h2>News Plan</h2><ul>
<li>Hourly Google Trends scan: USA, Canada, Australia, Japan, China</li>
<li>Publish slots: 7 AM, 9 AM, 12 PM, 3 PM, 6 PM, 9 PM ET</li>
<li>Every story: original words, named source, source link</li>
<li>Facebook auto-post: connect a Page to enable</li></ul></div></aside>"""

def write(path, content):
    full = os.path.join(DIST, path.lstrip("/"))
    os.makedirs(os.path.dirname(full), exist_ok=True)
    open(full,"w",encoding="utf-8").write(content)
    return path

PAGES=[]  # (path, title, lastmod)
def page(path, title, desc, body, **kw):
    html_doc = head(title, desc, path if path.endswith("/") else path+"/", **kw) + header(kw.get("active","")) + body + footer()
    # head() already closed; header starts body. active is not a head kw:
    write(os.path.join(path.strip("/"),"index.html") if path!="/" else "index.html", html_doc)
    PAGES.append(path)

# monkey-patch: page() passes active into head -> strip it
_orig_head = head
def head2(*args, **kwargs):
    kwargs.pop("active",None); return _orig_head(*args,**kwargs)
head = head2

def breadcrumb(items):
    return {"@type":"BreadcrumbList","itemListElement":[{"@type":"ListItem","position":i+1,"name":n,"item":BASE+u} for i,(n,u) in enumerate(items)]}

def build():
    if os.path.exists(DIST): shutil.rmtree(DIST)
    os.makedirs(DIST)
    # assets
    shutil.copytree(os.path.join(ROOT,"assets"), os.path.join(DIST,"assets"))
    # decode base64 images (repo stores .jpg.b64 text so GitHub push stays UTF-8)
    imgdir=os.path.join(DIST,"assets/img")
    for f in os.listdir(imgdir):
        if f.endswith(".b64"):
            raw=base64.b64decode(open(os.path.join(imgdir,f)).read())
            open(os.path.join(imgdir,f[:-4]),"wb").write(raw)
            os.remove(os.path.join(imgdir,f))
    # og default = capitol
    src=os.path.join(DIST,"assets/img/capitol.jpg")
    if os.path.exists(src): shutil.copy(src, os.path.join(DIST,"assets/img/og-default.jpg"))
    write("assets/style.css", CSS); write("assets/app.js", JS)
    write("favicon.svg", '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="12" fill="#0a1f44"/><path d="M8 34h14l6-16 8 28 6-12h14" stroke="#e63946" stroke-width="5" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>')

    lead = ART[0]; rest = ART[1:]
    lw,lh = dims(lead)
    home_body = f"""<main id="main" class="wrap">
<section class="hero-grid"><article class="lead">
<p class="kicker"><a href="/category/{slugify(lead['category'])}/">{esc(lead['category'])}</a> · Top story</p>
<h1><a href="{art_url(lead)}">{esc(lead['title'])}</a></h1><p class="dek">{esc(lead['dek'])}</p>
<figure><a href="{art_url(lead)}"><img src="{img_url(lead)}" alt="{esc(lead['alt'])}" width="{lw}" height="{lh}" fetchpriority="high"></a>
<figcaption>{esc(lead['caption'])}</figcaption></figure>
<p class="meta"><time datetime="{esc(lead['published'])}">{fmt_date(lead)} · {fmt_time(lead)}</time> · Source: {esc(lead['source_name'])}</p>
</article>{trending_rail()}</section>
<section aria-label="Latest news"><h2 class="section-title">Latest U.S. and world news</h2>
<div class="grid">{''.join(card(a) for a in rest[:5])}</div>{ad_slot('in_feed')}
<div class="grid">{''.join(card(a) for a in rest[5:])}</div></section>
<section class="explain"><h2>How PulseWire Global works</h2>
<p>PulseWire Global checks Google Trends every hour for the United States first, then Canada, Australia, Japan and China. When a story is verified from a named source, AI rewrites it in original words, links the source, and publishes it at times U.S. readers are active. We do not copy article text, invent quotes, or present file photos as photos of an event.</p>
<p><a href="/editorial-policy/">Read our editorial policy</a> · <a href="/faq/">Frequently asked questions</a> · <a href="/e-paper/">Today's e-paper</a></p></section>
</main>"""
    page("/", f"{SITE} — U.S. News, World News, Tech, Business and Sports Updated Hourly",
         "PulseWire Global brings hourly U.S. news plus Canada, Australia, Japan and China coverage: politics, tech, business, sports, local news and weather, rewritten in original words with named sources.",
         home_body, extra_ld=[{"@type":"ItemList","itemListElement":[{"@type":"ListItem","position":i+1,"url":BASE+art_url(a),"name":a["title"]} for i,a in enumerate(ART[:10])]}], keywords="US news, breaking news, world news, Google Trends, Canada news, Australia news, Japan news, China news")

    # articles
    for a in ART:
        w,h = dims(a)
        related = [x for x in ART if x["slug"]!=a["slug"] and (x["category"]==a["category"] or x["country"]==a["country"])][:4] or ART[1:5]
        paras = "".join(f"<p>{esc(p)}</p>" for p in a["body"])
        # insert in-article ad after first paragraph
        parts = a["body"]
        body_html = f"<p>{esc(parts[0])}</p>" + ad_slot("in_article") + "".join(f"<p>{esc(p)}</p>" for p in parts[1:])
        keys = "".join(f"<li>{esc(k)}</li>" for k in a["key_points"])
        tags = "".join(f'<li><a href="/search/?q={esc(t)}">{esc(t)}</a></li>' for t in a["tags"])
        credit = f' <a href="{esc(a["credit_url"])}" rel="noopener">Photo source</a>.' if a.get("credit_url") else ""
        ld_article = {"@type":"NewsArticle","@id":BASE+art_url(a)+"#article","headline":a["title"],"description":a["dek"],
            "image":[BASE+img_url(a)],"datePublished":a["published"],"dateModified":a["published"],
            "author":{"@type":"Organization","name":SITE+" Newsroom","url":BASE+"/about/"},
            "publisher":{"@id":BASE+"/#organization"},"mainEntityOfPage":BASE+art_url(a),
            "articleSection":a["category"],"keywords":a.get("keywords",""),"inLanguage":"en-US",
            "isAccessibleForFree":True,"citation":a["source_url"],"thumbnailUrl":BASE+img_url(a),"wordCount":sum(len(p.split()) for p in a["body"]),"speakable":{"@type":"SpeakableSpecification","cssSelector":["h1",".dek",".keypoints"]}}
        body = f"""<main id="main" class="wrap article-wrap"><article class="story">
<nav class="crumbs" aria-label="Breadcrumb"><a href="/">Home</a> › <a href="/category/{slugify(a['category'])}/">{esc(a['category'])}</a> › <span>{esc(a['country'])}</span></nav>
<p class="kicker">{esc(a['category'])} · {esc(a['country'])} news</p>
<h1>{esc(a['title'])}</h1><p class="dek">{esc(a['dek'])}</p>
<p class="byline">By {esc(SITE)} Newsroom · <time datetime="{esc(a['published'])}">{fmt_date(a)}, {fmt_time(a)}</time></p>
<div class="story-tools"><button type="button" id="listen-btn">Listen to this story</button>
<button type="button" id="bookmark-btn" data-slug="{esc(a['slug'])}" data-title="{esc(a['title'])}">Save story</button>
<button type="button" id="share-btn">Share</button></div>
<figure><img src="{img_url(a)}" alt="{esc(a['alt'])}" width="{w}" height="{h}" fetchpriority="high">
<figcaption>{esc(a['caption'])}{credit}</figcaption></figure>
<section class="keypoints" aria-label="Key points"><h2>Key points</h2><ul>{keys}</ul></section>
<div class="story-body">{body_html}</div>
<section class="why"><h2>Why it matters</h2><p>{esc(a['why'])}</p></section>
<p class="source">Source: <a href="{esc(a['source_url'])}" rel="noopener">{esc(a['source_name'])}</a>. This story was AI-written from the named source and rewritten in original words. Read the original reporting at the source link.</p>
<ul class="tags">{tags}</ul>
</article><section aria-label="Related stories"><h2 class="section-title">Related stories</h2>
<div class="grid">{''.join(card(x) for x in related)}</div></section></main>"""
        page(art_url(a), f"{a['title']} | {SITE}", a["dek"], body, image=img_url(a), typ="article",
             keywords=a.get("keywords",""), active=a["category"],
             extra_ld=[ld_article, breadcrumb([("Home","/"),(a["category"],f"/category/{slugify(a['category'])}/"),(a["title"],art_url(a))])])

    # category + country pages
    def listing(path, title, desc, items, active="", seo_title=None):
        cards = "".join(card(a) for a in items) if items else "<p>No stories in this section yet. New verified stories are added hourly — check the <a href='/'>homepage</a> for the latest.</p>"
        body = f"""<main id="main" class="wrap"><h1>{esc(title)}</h1><p class="dek">{esc(desc)}</p>
{ad_slot('leaderboard')}<div class="grid">{cards}</div>{trending_rail()}</main>"""
        page(path, seo_title or f"{title} | {SITE}", desc, body, active=active,
             extra_ld=[breadcrumb([("Home","/"),(title,path)])])
    for c in CATEGORIES:
        items = ART if c=="Top Stories" else [a for a in ART if a["category"]==c or a["country"]==c]
        listing(f"/category/{slugify(c)}/", f"{c} News",
                f"Latest {c} news from PulseWire Global, updated hourly from Google Trends and verified sources with original-word reporting and source links.",
                items, active=c, seo_title=f"{c} News Headlines, Updated Hourly | {SITE}")
    for c in COUNTRIES:
        items = ART if c=="Global" else [a for a in ART if a["country"]==c]
        listing(f"/country/{slugify(c)}/", f"{c} News",
                f"Latest news for readers in {c}: national, local, tech, business and sports stories updated hourly with named sources.",
                items, seo_title=f"{c} Edition — National, Local and Trending News | {SITE}")

    # static pages
    for slug,title,desc,content in STATIC_PAGES:
        body = f"""<main id="main" class="wrap narrow"><h1>{esc(title)}</h1>{content}{ad_slot('in_article')}</main>"""
        extra = [breadcrumb([("Home","/"),(title,f"/{slug}/")])]
        if slug=="faq": extra.append(FAQ_LD)
        page(f"/{slug}/", f"{title} | {SITE}", desc, body, extra_ld=extra)

    # e-paper
    ep_items = "".join(f'<article class="ep-item"><p class="kicker">{esc(a["category"])} · {esc(a["country"])}</p><h3><a href="{art_url(a)}">{esc(a["title"])}</a></h3><p>{esc(a["dek"])}</p></article>' for a in ART)
    lw,lh=dims(lead)
    ep = f"""<main id="main" class="wrap epaper"><p class="ep-date">{fmt_date(lead)} · Eastern Time edition</p>
<h1>{esc(SITE)} E-Paper</h1><article class="ep-lead"><h2><a href="{art_url(lead)}">{esc(lead['title'])}</a></h2><p class="dek">{esc(lead['dek'])}</p>
<img src="{img_url(lead)}" alt="{esc(lead['alt'])}" width="{lw}" height="{lh}"><figcaption>{esc(lead['caption'])}</figcaption></article>
<div class="ep-grid">{ep_items}</div><p><button type="button" onclick="window.print()">Print this edition</button></p></main>"""
    page("/e-paper/", f"Today's E-Paper | {SITE}", "The PulseWire Global daily e-paper: today's top U.S. and world stories in a print-friendly front-page edition.", ep)

    # search + saved (noindex)
    index_json = json.dumps([{"t":a["title"],"d":a["dek"],"u":art_url(a),"c":a["category"],"k":" ".join(a["tags"])} for a in ART])
    search_body = f"""<main id="main" class="wrap narrow"><h1>Search PulseWire Global</h1>
<form class="search" action="/search/" method="get" role="search"><label class="sr" for="q2">Search news</label><input id="q2" name="q" type="search" placeholder="Search news, topics, places"><button type="submit">Search</button></form>
<div id="search-results" aria-live="polite"></div>
<script type="application/json" id="search-index">{index_json}</script></main>"""
    page("/search/", f"Search | {SITE}", "Search PulseWire Global news stories.", search_body, noindex=True)
    saved_body = """<main id="main" class="wrap narrow"><h1>Saved stories</h1><div id="saved-list"><p>No saved stories yet. Use “Save story” on any article.</p></div></main>"""
    page("/saved/", f"Saved Stories | {SITE}", "Your saved PulseWire Global stories on this device.", saved_body, noindex=True)

    # 404
    nf = head(f"Page Not Found | {SITE}", "The page you requested could not be found on PulseWire Global.", "/404.html", noindex=True) + header() + \
         """<main id="main" class="wrap narrow"><h1>Page not found</h1><p>That page does not exist or has moved. Read the <a href="/">latest news</a> or browse <a href="/category/top-stories/">top stories</a>.</p></main>""" + footer()
    write("404.html", nf)

    write_feeds()
    print(f"Built {len(PAGES)} pages, {len(ART)} articles -> {DIST}")

def write_feeds():
    now = datetime.now(timezone.utc)
    urls = [p for p in PAGES if p not in ("/search/","/saved/")]
    def lastmod(p):
        for a in ART:
            if art_url(a)==p: return dt(a).date().isoformat()
        return ART[0]["published"][:10]
    sm = ['<?xml version="1.0" encoding="UTF-8"?>','<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">']
    for p in urls:
        pri = "1.0" if p=="/" else ("0.9" if p.startswith("/news/") else "0.7")
        img = ""
        for a in ART:
            if art_url(a)==p: img = f"<image:image><image:loc>{xesc(BASE+img_url(a))}</image:loc><image:title>{xesc(a['title'])}</image:title></image:image>"
        sm.append(f"<url><loc>{xesc(BASE+p)}</loc><lastmod>{lastmod(p)}</lastmod><changefreq>hourly</changefreq><priority>{pri}</priority>{img}</url>")
    sm.append("</urlset>"); write("sitemap.xml","\n".join(sm))
    # news sitemap: articles from last 2 days (Google News rule)
    recent = [a for a in ART if dt(a) >= now - timedelta(days=2)]
    ns = ['<?xml version="1.0" encoding="UTF-8"?>','<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">']
    for a in recent:
        ns.append(f"<url><loc>{xesc(BASE+art_url(a))}</loc><news:news><news:publication><news:name>{xesc(SITE)}</news:name><news:language>en</news:language></news:publication><news:publication_date>{xesc(a['published'])}</news:publication_date><news:title>{xesc(a['title'])}</news:title></news:news></url>")
    ns.append("</urlset>"); write("news-sitemap.xml","\n".join(ns))
    # rss
    items=""
    for a in ART:
        items += (f"<item><title>{xesc(a['title'])}</title><link>{xesc(BASE+art_url(a))}</link>"
                  f"<guid isPermaLink='true'>{xesc(BASE+art_url(a))}</guid><description>{xesc(a['dek'])}</description>"
                  f"<category>{xesc(a['category'])}</category><pubDate>{format_datetime(dt(a))}</pubDate>"
                  f"<enclosure url='{xesc(BASE+img_url(a))}' type='image/jpeg'/></item>")
    write("rss.xml", f"""<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>{xesc(SITE)}</title><link>{BASE}/</link><description>{xesc(cfg['tagline'])}</description><language>en-us</language>{items}</channel></rss>""")
    bots = ["Googlebot","Bingbot","GPTBot","ClaudeBot","PerplexityBot","OAI-SearchBot","Google-Extended","CCBot","Applebot"]
    robots = "\n".join([f"User-agent: {b}\nAllow: /" for b in bots] +
        [f"\nUser-agent: *\nAllow: /\n\nSitemap: {BASE}/sitemap.xml\nSitemap: {BASE}/news-sitemap.xml\n"])
    write("robots.txt", robots)
    headlines = "\n".join(f"- [{a['title']}]({BASE}{art_url(a)}): {a['dek']}" for a in ART[:10])
    write("llms.txt", f"""# {SITE}
> {cfg['tagline']} English-language AI news site for the USA first, plus Canada, Australia, Japan and China. Stories are rewritten in original words from named sources and linked for verification. Updated hourly from Google Trends.

## Sections
- [Top Stories]({BASE}/category/top-stories/)
- [USA]({BASE}/category/usa/) - [Canada]({BASE}/category/canada/) - [Australia]({BASE}/category/australia/) - [Japan]({BASE}/category/japan/) - [China]({BASE}/category/china/)
- [Tech]({BASE}/category/tech/) - [Business]({BASE}/category/business/) - [Sports]({BASE}/category/sports/) - [Local]({BASE}/category/local/) - [Weather]({BASE}/category/weather/)
- [E-Paper]({BASE}/e-paper/) - [FAQ]({BASE}/faq/) - [Editorial policy]({BASE}/editorial-policy/)

## Latest headlines
{headlines}
""")
    if cfg.get("indexnow_key"): write(cfg["indexnow_key"]+".txt", cfg["indexnow_key"]+"\n")
    # ads.txt
    if ADS_ID:
        pub = ADS_ID.replace("ca-","")
        write("ads.txt", f"google.com, {pub}, DIRECT, f08c47fec0942fa0\n")
    else:
        write("ads.txt", "# PulseWire Global ads.txt\n# Add your Google AdSense publisher line here after approval, for example:\n# google.com, pub-XXXXXXXXXXXXXXXX, DIRECT, f08c47fec0942fa0\n# Then set adsense_client_id in config.json and rebuild. See ADS-SETUP.md.\n")

FAQS=[
("What is PulseWire Global?","PulseWire Global is an English-language AI news website for readers in the United States first, plus Canada, Australia, Japan and China. It checks Google Trends every hour, verifies stories from named sources, rewrites them in original words, and publishes with source links so readers can check the original reporting themselves."),
("How does PulseWire choose which stories to publish?","Every hour PulseWire scans Google Trends for the USA, Canada, Australia, Japan and China, then matches rising searches against reputable news sources. A story is published only when the underlying facts can be verified from a named source. Search volume is reported in Google's buckets, never as invented exact counts."),
("Is PulseWire content written by AI?","Yes, stories are AI-written from named sources and rewritten in original words rather than copied. Each article names its source and links to the original reporting. File photos are labelled and credited, and are never presented as photographs of the event itself. Corrections are published openly when errors are found."),
("How often is PulseWire Global updated?","PulseWire checks Google Trends every hour and publishes regularly at U.S.-active Eastern times: about 7 AM, 9 AM, 12 PM, 3 PM, 6 PM and 9 PM. Verified breaking stories can be published sooner. The homepage, category pages, RSS feed and sitemaps are regenerated with every update."),
("Which countries and topics does PulseWire cover?","Coverage is USA-first, with dedicated editions for Canada, Australia, Japan and China. Sections include national news, local news, technology, business, sports, entertainment and weather. Readers can browse by country, by category, search the archive, save stories on their device, listen to articles, or read the daily e-paper edition."),
("How can I advertise on PulseWire Global?","Advertisers can reach PulseWire readers in the USA, Canada, Australia, Japan and China through clearly labelled advertisement slots on the homepage, article pages and section pages. Use the contact page to ask about placements. PulseWire never runs fake third-party ads or disguises advertising as editorial content."),
]
FAQ_LD={"@type":"FAQPage","mainEntity":[{"@type":"Question","name":q,"acceptedAnswer":{"@type":"Answer","text":a}} for q,a in FAQS]}
faq_html="".join(f"<section><h2>{esc(q)}</h2><p>{esc(a)}</p></section>" for q,a in FAQS)

STATIC_PAGES=[
("about","About PulseWire Global","About PulseWire Global: an hourly AI news site for the USA, Canada, Australia, Japan and China, rewritten in original words from named sources.",
 "<p>PulseWire Global is an English-language news website built for readers in the United States first, with dedicated coverage for Canada, Australia, Japan and China. It was founded in December 2026 to answer a simple question: what is America searching for right now, and what is actually true about it?</p><h2>What we publish</h2><p>National and local U.S. news, technology, business, sports, entertainment and weather, plus the stories rising in Canada, Australia, Japan and China. Every hour we check Google Trends, verify the underlying story from a named source, and rewrite it in original words with a link to the original reporting.</p><h2>Our promise</h2><p>No copied article text. No invented quotes, numbers, reader counts or testimonials. File photos are labelled and credited. When we get something wrong, we correct it openly on our <a href='/corrections/'>corrections page</a>.</p>"),
("editorial-policy","Editorial Policy","PulseWire Global editorial policy: original-word AI rewriting, named sources, labelled file photos, no invented facts, and open corrections.",
 "<h2>Original words, named sources</h2><p>Every PulseWire story is written from a named source and rewritten in original words. We do not copy sentences from other publishers, and every article links to its source so readers can verify the reporting. Facts we cannot verify are not published.</p><h2>Numbers and search data</h2><p>Google Trends volumes are reported in Google's own buckets, such as 500K+, which are ranges rather than exact counts. We never invent statistics, quotes, view counts or reader numbers.</p><h2>Photos</h2><p>Photographs are realistic file photos that illustrate a story's subject. Captions label them as file or illustrative photos and credit the source page. We never present a stock or file photo as a photograph of the event itself.</p><h2>AI disclosure</h2><p>Stories are AI-written under the rules on this page. Advertising is always labelled Advertisement and is never disguised as editorial content.</p>"),
("privacy-policy","Privacy Policy","PulseWire Global privacy policy, including Google AdSense advertising cookies, analytics, bookmarks and newsletter data.",
 "<h2>What we collect</h2><p>PulseWire Global is a static news website. Bookmarks and newsletter signups are stored in your own browser on your device until our mailing service launches; they are not sent to us. We do not ask for accounts or passwords.</p><h2>Advertising and cookies</h2><p>When Google AdSense is enabled on this site, Google and its partners may use cookies, including the DoubleClick cookie, to serve ads based on your prior visits to this and other websites. You can opt out of personalised advertising through Google Ads Settings, and control cookies in your browser settings. Ad slots are always labelled Advertisement.</p><h2>Analytics</h2><p>If analytics is enabled, it is used in aggregate to understand which sections readers use. We do not sell personal information.</p><h2>Your choices</h2><p>You can clear bookmarks and signup data at any time by clearing your browser site data. Questions can be sent through the <a href='/contact/'>contact page</a>.</p>"),
("terms","Terms of Use","PulseWire Global terms of use for readers, including content ownership, source links and advertising.",
 "<p>By reading PulseWire Global you agree to these terms. Articles are original-word summaries written from named sources; the underlying reporting belongs to those sources, which we link on every story. You may share links to our articles freely. Do not republish full article text as your own.</p><p>News changes quickly. We work to verify facts before publishing and correct errors openly, but we cannot guarantee that every developing story is complete at the moment you read it. Always check the linked source for the latest official information, especially for safety, health and financial decisions.</p><p>Advertisements are labelled and are the responsibility of the advertiser. PulseWire Global is not responsible for third-party websites reached through source or advertisement links.</p>"),
("contact","Contact PulseWire Global","Contact PulseWire Global for news tips, corrections and advertising enquiries.",
 "<p>For corrections, please include the article headline and what should change, with a source we can verify. For advertising, tell us which audience and section you want to reach: USA, Canada, Australia, Japan or China.</p><p>Our public contact email will be published here once the mailbox is connected. Until then, this page is the honest status: we will not print an address that does not work. Readers can follow new stories through the <a href='/rss.xml'>RSS feed</a> and the daily <a href='/e-paper/'>e-paper</a>.</p>"),
("corrections","Corrections Policy","How PulseWire Global corrects errors: open corrections, updated timestamps and source verification.",
 "<p>When PulseWire Global publishes something wrong, we correct the article, note what changed, and keep the source link visible so readers can check. Developing stories are labelled as such in the text, and unconfirmed details are described as unconfirmed rather than stated as fact.</p><p>To request a correction, use the <a href='/contact/'>contact page</a> with the headline and a verifiable source. Search-volume figures are Google Trends buckets; if a bucket is misreported, that is treated as an error and corrected like any other.</p>"),
("faq","Frequently Asked Questions","Answers about PulseWire Global: hourly Google Trends updates, AI-written original-word stories, countries covered and advertising.",faq_html),
]

CSS="""
:root{--navy:#0a1f44;--navy2:#122c5c;--red:#c8102e;--ink:#14181f;--muted:#5b6472;--line:#dfe3ea;--bg:#fff;--soft:#f4f6fa;--card:#fff}
[data-theme=dark]{--ink:#eef1f6;--muted:#a7b0bf;--line:#2a3446;--bg:#0c1220;--soft:#131c2e;--card:#111a2c}
*{box-sizing:border-box}html{scroll-behavior:smooth;overflow-x:clip}body{margin:0;overflow-x:clip;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;color:var(--ink);background:var(--bg);line-height:1.55}
a{color:inherit}.wrap{max-width:1180px;margin:0 auto;padding:0 16px}.sr{position:absolute;left:-9999px}.skip{position:absolute;left:-9999px}.skip:focus{left:8px;top:8px;background:var(--navy);color:#fff;padding:8px;z-index:9}
.topbar{background:var(--navy);color:#dbe4f5;font-size:.85rem}.topbar-in{display:flex;gap:14px;align-items:center;min-height:44px;flex-wrap:wrap}
.topbar a{color:#dbe4f5;text-decoration:none;padding:10px 4px}.countries{display:flex;gap:6px;margin-left:auto;flex-wrap:wrap}
#theme-btn{min-height:44px;background:transparent;border:1px solid #47608f;color:#fff;border-radius:8px;padding:6px 12px;cursor:pointer}
.masthead{border-bottom:3px solid var(--red);padding:18px 0 12px}.masthead .wrap{display:flex;align-items:center;gap:18px;flex-wrap:wrap}
.brand{display:flex;align-items:center;gap:12px;text-decoration:none}.brand-mark{background:var(--navy);color:#fff;font-weight:800;border-radius:10px;padding:10px 12px;letter-spacing:.5px}
.brand-name{font-family:Georgia,"Times New Roman",serif;font-size:2rem;font-weight:800;color:var(--navy)}[data-theme=dark] .brand-name{color:#fff}
.brand-name em{color:var(--red);font-style:normal}.tagline{color:var(--muted);margin:0;flex:1;min-width:200px}
.search{display:flex;gap:8px}.search input{min-height:44px;padding:10px 12px;border:1px solid var(--line);border-radius:8px;background:var(--card);color:var(--ink);min-width:0}
.search button,.story-tools button,#newsletter button,.epaper button{min-height:44px;background:var(--red);color:#fff;border:0;border-radius:8px;padding:10px 16px;font-weight:700;cursor:pointer}
.mainnav{background:var(--navy);position:sticky;top:0;z-index:5}.nav-in{display:flex;gap:4px;overflow-x:auto;scrollbar-width:none}
.mainnav a{color:#fff;text-decoration:none;padding:12px 10px;white-space:nowrap;font-weight:600;min-height:44px;display:flex;align-items:center}
.mainnav a.active{background:var(--red)}
.ticker{background:var(--soft);border-bottom:1px solid var(--line);overflow:hidden}.ticker-in{display:flex;gap:12px;align-items:center;min-height:44px}
.ticker strong{color:var(--red);text-transform:uppercase;font-size:.8rem;letter-spacing:.08em}.ticker-track{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ticker-track a{text-decoration:none}.ticker-track a:hover{text-decoration:underline}
.ad{margin:16px 0;text-align:center;overflow:hidden}.ad iframe{max-width:100%}.ad-wide{display:none}@media(min-width:780px){.ad-wide{display:block}}.ad-label{display:block;font-size:.68rem;letter-spacing:.14em;text-transform:uppercase;color:var(--muted);margin-bottom:6px}
.house-ad{display:block;border:1px dashed var(--line);border-radius:12px;padding:18px;text-decoration:none;background:var(--soft)}
.house-ad strong{display:block;font-family:Georgia,serif;font-size:1.2rem;color:var(--navy)}[data-theme=dark] .house-ad strong{color:#fff}
.house-ad span{color:var(--muted)}
.hero-grid{display:grid;grid-template-columns:2fr 1fr;gap:24px;margin-top:20px}
.kicker{color:var(--red);font-weight:800;text-transform:uppercase;font-size:.78rem;letter-spacing:.08em;margin:0 0 6px}.kicker a{text-decoration:none}
h1{font-family:Georgia,"Times New Roman",serif;font-size:2.4rem;line-height:1.12;margin:.2em 0}h1 a,h2 a,h3 a{text-decoration:none}h1 a:hover,h3 a:hover{text-decoration:underline}
.dek{font-size:1.12rem;color:var(--muted)}figure{margin:14px 0}figure img,.lead img,.ep-lead img{width:100%;height:auto;border-radius:14px;display:block}
figcaption{font-size:.85rem;color:var(--muted);margin-top:6px}.meta,.byline{color:var(--muted);font-size:.9rem}
.rail{background:var(--soft);border:1px solid var(--line);border-radius:14px;padding:16px;height:fit-content}
.rail h2,.newsplan h2{font-family:Georgia,serif;margin-top:0}.rail-note{color:var(--muted);font-size:.88rem}
.trends{padding-left:20px}.trends li{margin:10px 0}.trend-term{display:block;font-weight:700}.trend-meta{color:var(--muted);font-size:.88rem}
.section-title{font-family:Georgia,serif;border-bottom:3px solid var(--red);padding-bottom:6px;margin:28px 0 16px}
.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:18px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;overflow:hidden;display:flex;flex-direction:column}
.card-img img{width:100%;height:190px;object-fit:cover;display:block}.card-body{padding:14px}.card h3{font-family:Georgia,serif;margin:.3em 0;line-height:1.25}
.card p{color:var(--muted)}
.explain{background:var(--soft);border-radius:14px;padding:20px;margin:28px 0}
.article-wrap{max-width:860px}.story h1{font-size:2.5rem}.story-body p{font-size:1.08rem}
.keypoints,.why{background:var(--soft);border-left:4px solid var(--red);border-radius:10px;padding:14px 18px;margin:18px 0}
.story-tools{display:flex;gap:8px;flex-wrap:wrap;margin:12px 0}.story-tools button{background:var(--navy)}
.source{background:var(--soft);padding:14px;border-radius:10px}.tags{list-style:none;display:flex;gap:8px;flex-wrap:wrap;padding:0}
.tags a{border:1px solid var(--line);border-radius:999px;padding:8px 12px;text-decoration:none;display:inline-block}
.crumbs{color:var(--muted);margin-top:16px}.narrow{max-width:820px}.narrow h1{margin-top:24px}
.epaper h1{text-align:center;border-bottom:4px double var(--ink);padding-bottom:10px}.ep-date{text-align:center;color:var(--muted);margin-top:20px}
.ep-grid{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin-top:20px}.ep-item{border-top:2px solid var(--ink);padding-top:8px}
.site-footer{background:var(--navy);color:#dbe4f5;margin-top:40px;padding:28px 0 16px}.site-footer a{color:#fff}
.foot-grid{display:grid;grid-template-columns:2fr 1fr 1fr 2fr;gap:22px}.foot-brand{font-family:Georgia,serif;font-size:1.4rem;color:#fff;font-weight:800}
.site-footer ul{list-style:none;padding:0}.site-footer li{margin:6px 0}
#newsletter{display:flex;gap:8px;flex-wrap:wrap}#newsletter input{min-height:44px;border-radius:8px;border:1px solid #47608f;padding:10px;flex:1;min-width:180px}
.foot-base{border-top:1px solid #2a4470;margin-top:18px;padding-top:12px;font-size:.88rem}
@media(max-width:900px){.hero-grid{grid-template-columns:1fr}.grid{grid-template-columns:1fr 1fr}.foot-grid{grid-template-columns:1fr 1fr}}
@media(max-width:560px){.grid{grid-template-columns:1fr}.ep-grid{grid-template-columns:1fr}.foot-grid{grid-template-columns:1fr}
h1{font-size:1.85rem}.story h1{font-size:1.9rem}.brand-name{font-size:1.55rem}.search{width:100%}.search input{flex:1}
.topbar-note{display:none}.card-img img{height:210px}}
@media print{.topbar,.mainnav,.ticker,.ad,.site-footer,.story-tools{display:none}}
"""

JS="""
(function(){
var root=document.documentElement;
try{if(localStorage.getItem('pw-theme')==='dark')root.setAttribute('data-theme','dark');}catch(e){}
var tb=document.getElementById('theme-btn');
if(tb)tb.addEventListener('click',function(){var d=root.getAttribute('data-theme')==='dark';root.setAttribute('data-theme',d?'light':'dark');try{localStorage.setItem('pw-theme',d?'light':'dark');}catch(e){}});
function clock(){var el=document.getElementById('et-clock');if(!el)return;
try{el.textContent=new Intl.DateTimeFormat('en-US',{timeZone:'America/New_York',weekday:'short',month:'short',day:'numeric',hour:'numeric',minute:'2-digit',timeZoneName:'short'}).format(new Date());}catch(e){}}
clock();setInterval(clock,30000);
var lb=document.getElementById('listen-btn');
if(lb)lb.addEventListener('click',function(){if(!('speechSynthesis' in window)){lb.textContent='Listen not supported here';return;}
if(speechSynthesis.speaking){speechSynthesis.cancel();lb.textContent='Listen to this story';return;}
var t=document.querySelector('.story h1').textContent+'. '+Array.from(document.querySelectorAll('.story-body p')).map(function(p){return p.textContent;}).join(' ');
var u=new SpeechSynthesisUtterance(t);u.lang='en-US';u.onend=function(){lb.textContent='Listen to this story';};
lb.textContent='Stop listening';speechSynthesis.speak(u);});
function saved(){try{return JSON.parse(localStorage.getItem('pw-saved')||'[]');}catch(e){return[];}}
var bb=document.getElementById('bookmark-btn');
if(bb){var slug=bb.getAttribute('data-slug');
function paint(){bb.textContent=saved().some(function(s){return s.slug===slug;})?'Saved ✓':'Save story';}
paint();bb.addEventListener('click',function(){var s=saved();
if(s.some(function(x){return x.slug===slug;}))s=s.filter(function(x){return x.slug!==slug;});
else s.push({slug:slug,title:bb.getAttribute('data-title'),url:location.pathname});
try{localStorage.setItem('pw-saved',JSON.stringify(s));}catch(e){}paint();});}
var sb=document.getElementById('share-btn');
if(sb)sb.addEventListener('click',function(){var data={title:document.title,url:location.href};
if(navigator.share)navigator.share(data);else if(navigator.clipboard)navigator.clipboard.writeText(location.href).then(function(){sb.textContent='Link copied';});});
var sl=document.getElementById('saved-list');
if(sl){var s=saved();if(s.length)sl.innerHTML=s.map(function(x){return '<p><a href="'+x.url+'">'+x.title+'</a></p>';}).join('');}
var nl=document.getElementById('newsletter');
if(nl)nl.addEventListener('submit',function(ev){ev.preventDefault();var em=document.getElementById('nl-email').value;
try{var list=JSON.parse(localStorage.getItem('pw-newsletter')||'[]');list.push(em);localStorage.setItem('pw-newsletter',JSON.stringify(list));}catch(e){}
document.getElementById('nl-msg').textContent='Saved on this device. We will confirm here when email sending launches — nothing was emailed yet.';});
var sr=document.getElementById('search-results');
if(sr){var q=(new URLSearchParams(location.search).get('q')||'').toLowerCase();
var input=document.getElementById('q2');if(input)input.value=q;
var idx=JSON.parse(document.getElementById('search-index').textContent);
var hits=idx.filter(function(a){return !q||(a.t+' '+a.d+' '+a.c+' '+a.k).toLowerCase().indexOf(q)>-1;});
sr.innerHTML=hits.length?hits.map(function(a){return '<article class="card" style="margin:12px 0"><div class="card-body"><p class="kicker">'+a.c+'</p><h3><a href="'+a.u+'">'+a.t+'</a></h3><p>'+a.d+'</p></div></article>';}).join(''):'<p>No stories matched. Try a topic like Congress, Netflix, weather or Canada.</p>';}
})();
"""

if __name__=="__main__":
    build()

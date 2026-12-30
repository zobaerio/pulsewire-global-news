#!/usr/bin/env python3
"""Pulswire static site generator (Python stdlib only).
Edit data/articles.json, run: python3 build.py  -> dist/ ready for Vercel.
"""
import json, os, shutil, html, re, base64, urllib.parse
from collections import Counter
from datetime import datetime, timezone, timedelta
from email.utils import format_datetime
from xml.sax.saxutils import escape as xesc

ROOT = os.path.dirname(os.path.abspath(__file__))
DIST = os.path.join(ROOT, "dist")
cfg = json.load(open(os.path.join(ROOT, "config.json")))
data = json.load(open(os.path.join(ROOT, "data/articles.json")))
try:
    GUIDES = json.load(open(os.path.join(ROOT, "data/guides.json")))["guides"]
except Exception:
    GUIDES = []
ART = sorted(data["articles"], key=lambda a: a["published"], reverse=True)
def _english_term(t):
    letters=[c for c in t if c.isalpha()]
    return bool(letters) and sum(c.isascii() for c in letters)/len(letters)>=0.9
TRENDING = sorted([t for t in data.get("trending", []) if _english_term(t.get("term",""))],
                  key=lambda x: 0 if x.get("geo")=="USA" else 1)
_seen=set(); TRENDING=[t for t in TRENDING if not (t["term"].lower() in _seen or _seen.add(t["term"].lower()))][:10]
# USA topical hubs: only where real coverage exists (no thin doorway pages)
USA_HUBS=[
 ("politics","U.S. Politics",r"trump|senate|congress|white house|election|supreme court|biden|governor|democrat|republican|immigr|visa|border",
  "U.S. politics news: the White House, Congress, elections, immigration and the Supreme Court, updated hourly from Google Trends and named sources."),
 ("economy","U.S. Economy",r"inflation|jobs|economy|stock|market|tariff|federal reserve|mortgage|gas price|unemployment|oil price|gold",
  "U.S. economy news: inflation, jobs, markets, tariffs, housing and gas prices, updated hourly with named sources."),
 ("technology","U.S. Technology & AI",r"\bai\b|openai|anthropic|nvidia|chip|semiconductor|cyber|software|apple|google|microsoft|tesla|spacex",
  "U.S. technology and AI news: artificial intelligence, chips, cybersecurity and the biggest American tech companies, updated hourly."),
 ("sports","U.S. Sports",r"nfl|nba|mlb|nhl|football|basketball|baseball|playoff|championship|olympic",
  "U.S. sports news: NFL, NBA, MLB, NHL and championship coverage updated hourly from named sources."),
]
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
def img_url(a):
    im = a["image"]
    return im if im.startswith(("http://", "https://")) else f"/assets/img/{im}"
def abs_img(a):
    u = img_url(a)
    return u if u.startswith("http") else BASE + u

# --- SEO normalization: real entity/topic tags, non-duplicate deks ---
KNOWN_ENTITIES = ["Donald Trump","Trump","Joe Biden","Biden","Senate","Congress","Supreme Court",
 "White House","Federal Reserve","Anthropic","OpenAI","xAI","Grok","Nvidia","Apple","Google",
 "Microsoft","Amazon","Netflix","Meta","Tesla","Ford","Boeing","NFL","NBA","MLB","NHL","FIFA",
 "World Cup","Ukraine","Russia","South Korea","North Korea","Iran","Israel","Gaza","Epstein",
 "American Airlines","TSMC","Intel","Samsung","TikTok","YouTube","Instagram","Bitcoin","Ethereum"]
TOPIC_WORDS = [("artificial intelligence","AI"),("deepfake","deepfakes"),("semiconductor","semiconductors"),
 ("chip","computer chips"),("recall","product recalls"),("snow","snow"),("storm","storms"),
 ("hurricane","hurricanes"),("wildfire","wildfires"),("flood","flooding"),("earthquake","earthquakes"),
 ("inflation","inflation"),("jobless","jobless claims"),("jobs","jobs"),("stock market","stock market"),
 ("election","elections"),("lawsuit","lawsuits"),("sue","lawsuits"),("court","courts"),
 ("tariff","tariffs"),("trade","trade"),("climate","climate"),("vaccine","vaccines"),
 ("football","football"),("soccer","soccer"),("baseball","baseball"),("basketball","basketball"),
 ("hockey","hockey"),("cyber","cybersecurity"),("hack","cybersecurity"),("privacy","privacy"),
 ("housing","housing"),("rent","rent"),("mortgage","mortgages"),("gasoline","gas prices"),
 ("oil","oil prices"),("gold","gold prices"),("crypto","cryptocurrency"),("space","space"),
 ("rocket","rockets"),("health","health"),("cancer","cancer"),("school","education"),
 ("university","universities"),("police","police"),("shooting","shootings"),("fire","fires")]
STOP_PHRASE = {"The","A","An","In","On","As","How","Why","What","When","Where","Who","This","That",
 "It","He","She","They","New","Latest","Breaking","Top","Best","First","Last","More","After",
 "Before","Over","Under","With","From","For","And","But","Or","If","At","By","To","Of",
 "Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday","January","February",
 "March","April","May","June","July","August","September","October","November","December"}
def extract_entities(title):
    found=[]
    if "Google Trends" in title: found.append("Google Trends")
    for e in KNOWN_ENTITIES:
        if e=="Google" and "Google Trends" in found: continue
        if re.search(r"\b"+re.escape(e)+r"\b", title) and e not in found:
            if e=="Trump" and "Donald Trump" in found: continue
            if e=="Biden" and "Joe Biden" in found: continue
            found.append(e)
    low=title.lower()
    for kw,tag in TOPIC_WORDS:
        if kw in low and tag not in found: found.append(tag)
    if len(found)<3:
        for m in re.finditer(r"\b(?:[A-Z][a-z]{2,}|[A-Z]{2,})(?:\s+(?:[A-Z][a-z]{2,}|[A-Z]{2,})){0,2}\b", title):
            p=m.group(0).strip()
            if p.split()[0] in STOP_PHRASE or len(p)<3: continue
            if any(w in {"Tops","Wins","Win","Says","Say","Gets","Get","Makes","Make","Takes","Take","Shows","Show","Drops","Rises","Falls","Hits","Beats","Leads","Calls","Wants","Needs","Searches","Demand","Demands","Report","Reports","News"} for w in p.split()): continue
            if p not in found and not any(p in f or f in p for f in found): found.append(p)
            if len(found)>=4: break
    return found[:4]
def normalize_article(a):
    # Rename 2026-12-31: PulseWire Global -> Pulswire in stored article text
    for k in ("dek","why","caption"):
        if a.get(k): a[k]=a[k].replace("PulseWire Global","Pulswire").replace("PulseWire","Pulswire")
    a["body"]=[b.replace("PulseWire Global","Pulswire").replace("PulseWire","Pulswire") for b in a.get("body",[])]
    a["key_points"]=[b.replace("PulseWire Global","Pulswire").replace("PulseWire","Pulswire") for b in a.get("key_points",[])]
    title=a["title"].strip(); a["title"]=title
    ents=extract_entities(title)
    generic={"breaking news",a["category"].lower(),a["country"].lower(),"top stories","local","entertainment"}
    raw=[t.strip() for t in a.get("tags",[]) if t and t.strip().lower() not in generic]
    tags=[]
    for t in raw+ents:  # stored tags first: Google-Trends term leads hashtags/keywords
        if t and t.lower() not in [x.lower() for x in tags]: tags.append(t)
    a["tags"]=(tags or [a["category"]])[:6]
    a["entities"]=ents
    dek=(a.get("dek") or "").strip()
    if not dek or dek.lower().startswith(title.lower()) or (title.lower() in dek.lower() and len(dek)<len(title)+60):
        topic=ents[0] if ents else a["category"]
        dek=(f"The latest on {topic}: {a['source_name']} reporting on this {a['category'].lower() if a['category']!=a['country'] else 'developing'} "
             f"story from {a['country']}, summarised by Pulswire with the original source linked "
             f"for verification.")
        a["dek"]=dek
    if a.get("body") and a["body"][0].lower().startswith(title.lower()):
        a["body"][0]=dek
    kp=[k for k in a.get("key_points",[]) if k and not k.lower().startswith(title.lower())]
    if not kp:
        kp=[dek, f"Reported by {a['source_name']} — the original reporting is linked at the end of this story.",
            f"Filed under {a['category']} · {a['country']} news, updated hourly as the story develops."]
    a["key_points"]=kp[:4]
    if (a.get("why") or "").startswith("This story is drawing attention"):
        topic=ents[0] if ents else a["category"]
        a["why"]=(f"{topic} is in focus for readers in {a['country']} right now. Pulswire links the "
                  f"original reporting by {a['source_name']} so every detail can be checked at the source.")
    kw=[]
    for t in a["tags"]+[a["country"]+" news",a["category"]+" news","Pulswire"]:
        if t.lower() not in [x.lower() for x in kw]: kw.append(t)
    a["keywords"]=", ".join(kw[:8])
    return a
ART=[normalize_article(a) for a in ART]
_tag_counts=Counter(t for a in ART for t in a["tags"])
TAG_PAGES={slugify(t):(t,[a for a in ART if t in a["tags"]])
           for t,c in _tag_counts.items() if c>=2}
POPULAR_TAGS=sorted(TAG_PAGES.values(),key=lambda x:-len(x[1]))[:12]
def hashtags(a):
    out=["#Pulswire"]
    for t in a["tags"]+[a["country"]]:
        words=t.split()
        h="#"+re.sub(r"[^A-Za-z0-9]","", "".join(w if (w.isupper() or any(c.isupper() for c in w[1:])) else w.capitalize() for w in words))
        if len(h)>2 and h not in out: out.append(h)
        if len(out)>=5: break
    return out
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
            f'<a class="house-ad" href="/contact/"><strong>Advertise with Pulswire</strong>'
            f'<span>Reach readers in the USA, Canada, Australia, Japan and China.</span></a></aside>')

def jsonld(objs):
    return '<script type="application/ld+json">' + json.dumps({"@context":"https://schema.org","@graph":objs},ensure_ascii=False) + "</script>"

ORG = {"@type":"NewsMediaOrganization","@id":BASE+"/#organization","name":SITE,"url":BASE+"/",
       "slogan":cfg["tagline"],"logo":{"@type":"ImageObject","url":BASE+"/assets/img/og-default.jpg","width":1200,"height":675},"ethicsPolicy":BASE+"/editorial-policy/","masthead":BASE+"/author/pulsewire-newsroom/",
       "publishingPrinciples":BASE+"/editorial-policy/","correctionsPolicy":BASE+"/corrections/",
       "areaServed":["US","CA","AU","JP","CN"],"sameAs":["https://www.facebook.com/profile.php?id=61597705023092"],"knowsAbout":["United States news","U.S. politics","U.S. economy","artificial intelligence","technology","sports","weather"],"contactPoint":{"@type":"ContactPoint","contactType":"editorial","url":BASE+"/contact/"}}
WEBSITE = {"@type":"WebSite","@id":BASE+"/#website","url":BASE+"/","name":SITE,"publisher":{"@id":BASE+"/#organization"},
           "inLanguage":"en-US","potentialAction":{"@type":"SearchAction","target":{"@type":"EntryPoint","urlTemplate":BASE+"/search/?q={search_term_string}"},"query-input":"required name=search_term_string"}}

def head(title, desc, path, image="/assets/img/og-default.jpg", typ="website", extra_ld=None, noindex=False, keywords="", article=None, preload_image=""):
    if len(desc)>165: desc=desc[:162].rsplit(" ",1)[0]+"…"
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
<meta property="og:image" content="{esc(image if image.startswith('http') else BASE+image)}">
<meta property="og:image:alt" content="{esc(title)}">
<meta property="og:image:type" content="image/jpeg">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="675">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(desc)}">
<meta name="twitter:image" content="{esc(image if image.startswith('http') else BASE+image)}">
<meta name="twitter:image:alt" content="{esc(title)}">
<meta name="theme-color" content="#0a1f44">
{('<link rel="preload" as="image" fetchpriority="high" href="'+esc(preload_image)+'">') if preload_image else ''}
<link rel="preconnect" href="https://www.googletagmanager.com">
<link rel="dns-prefetch" href="https://bauval.org">
{('<meta property="article:published_time" content="'+esc(article['published'])+'">'
     '<meta property="article:modified_time" content="'+esc(article['published'])+'">'
     '<meta property="article:section" content="'+esc(article['category'])+'">'
     '<meta property="article:author" content="'+BASE+'/author/pulsewire-newsroom/">'
     +''.join('<meta property="article:tag" content="'+esc(t)+'">' for t in article['tags'])) if article else ''}
{ver}{ads}{ga}
<link rel="stylesheet" href="/assets/style.css">
{jsonld(ld)}
</head>"""

def header(active=""):
    nav = "".join(f'<a href="/category/{slugify(c)}/"{" class=active" if c==active else ""}>{esc(c)}</a>' for c in CATEGORIES)
    countries = "".join(f'<a href="/country/{slugify(c)}/">{esc(c)}</a>' for c in COUNTRIES)
    ticker_items = "".join(f'<a href="{art_url(a)}">{esc(a["title"])}</a><span class="ticker-dot" aria-hidden="true">●</span>' for a in ART[:8])
    today = datetime.now(timezone(timedelta(hours=-5))).strftime("%A, %B %d, %Y")
    return f"""<body>
<a class="skip" href="#main">Skip to content</a>
<div class="topbar"><div class="wrap topbar-in">
<span class="topbar-date">{today}</span>
<span class="topbar-live"><span class="live-dot" aria-hidden="true"></span><span id="et-clock" aria-label="Eastern Time">Eastern Time</span></span>
<nav class="countries" aria-label="Editions"><span class="editions-label">Editions</span>{countries}</nav>
<button id="theme-btn" type="button" aria-label="Toggle dark mode">Dark</button>
</div></div>
<header class="masthead"><div class="wrap masthead-in">
<div class="masthead-side masthead-left"><p class="masthead-note">Updated every hour<br>from Google Trends</p></div>
<div class="masthead-center">
<a class="brand" href="/" aria-label="{esc(SITE)} home"><span class="brand-mark" aria-hidden="true"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M2 12h4l2.5-7 4 14 2.5-7H22"/></svg></span><span class="brand-name">Pulse<em>wire</em></span></a>
<p class="tagline">{esc(cfg['tagline'])}</p></div>
<div class="masthead-side masthead-right">
<form class="search" action="/search/" method="get" role="search"><label class="sr" for="q">Search news</label><input id="q" name="q" type="search" placeholder="Search news"><button type="submit" aria-label="Search">Search</button></form>
<a class="epaper-link" href="/e-paper/">Today's E-Paper</a></div>
</div></header>
<nav class="mainnav" aria-label="Categories"><div class="wrap nav-in">{nav}<a href="/guides/">Guides</a><a href="/e-paper/">E-Paper</a><a href="/saved/">Saved</a></div></nav>
<div class="ticker" aria-label="Latest headlines"><div class="wrap ticker-in"><strong class="ticker-label">Latest</strong>
<div class="ticker-viewport"><div class="ticker-track">{ticker_items}{ticker_items}</div></div></div></div>
<div class="wrap">{ad_slot('leaderboard')}</div>
"""

def footer():
    hub_footer="".join(f'<li><a href="/usa/{slug}/">{esc(name)} news</a></li>' for slug,name,pat,desc in USA_HUBS)
    cats = "".join(f'<li><a href="/category/{slugify(c)}/">{esc(c)} news</a></li>' for c in CATEGORIES)
    return f"""<footer class="site-footer"><div class="wrap foot-grid">
<div><p class="foot-brand">{esc(SITE)}</p><p>{esc(cfg['tagline'])} AI-written from named sources, rewritten in original words and linked for verification. No invented quotes, numbers or photos.</p></div>
<nav aria-label="Sections"><h2>Sections</h2><ul>{cats}</ul></nav>
<nav aria-label="About Pulswire"><h2>About</h2><ul>
<li><a href="/about/">About us</a></li><li><a href="/editorial-policy/">Editorial policy</a></li>
<li><a href="/corrections/">Corrections</a></li><li><a href="/faq/">FAQ</a></li>
<li><a href="/privacy-policy/">Privacy policy</a></li><li><a href="/terms/">Terms</a></li>
<li><a href="/disclaimer/">Disclaimer</a></li><li><a href="/cookies-policy/">Cookies policy</a></li>
<li><a href="/contact/">Contact</a></li><li><a href="/guides/">Guides</a></li>
<li><a href="/sitemap/">Sitemap</a></li><li><a href="/rss.xml">RSS feed</a></li></ul>
<p class="foot-social"><a href="https://www.facebook.com/profile.php?id=61597705023092" target="_blank" rel="noopener noreferrer" aria-label="Pulswire on Facebook"><svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M13.5 21v-7h2.4l.4-3h-2.8V9.1c0-.9.3-1.5 1.6-1.5h1.3V4.9c-.6-.1-1.4-.2-2.2-.2-2.2 0-3.7 1.3-3.7 3.8V11H8v3h2.5v7h3z"/></svg><span>Follow Pulswire on Facebook</span></a></p></nav>
<nav aria-label="Popular topics"><h2>U.S. hubs</h2><ul>{hub_footer}</ul><h2>Popular topics</h2><ul class="foot-tags">{''.join(f'<li><a href="/tag/{slugify(t)}/">{esc(t)}</a></li>' for t,_ in POPULAR_TAGS)}</ul></nav>
<div><h2>Morning briefing</h2><p>Get the top U.S. stories in one short email. Signup is stored on this device until our mailing service launches — we will not pretend an email was sent.</p>
<form id="newsletter"><label class="sr" for="nl-email">Email address</label><input id="nl-email" type="email" required placeholder="you@example.com"><button type="submit">Sign up</button><p id="nl-msg" role="status"></p></form></div>
</div><div class="wrap foot-editions"><span>Editions:</span>{''.join(f'<a href="/country/{slugify(c)}/">{esc(c)}</a>' for c in COUNTRIES)}</div><div class="wrap foot-base"><p>© 2026 {esc(SITE)}. All rights reserved. File photos are labelled and credited; they illustrate stories and are not presented as photos of the event itself.</p><p>Developed by <a href="https://zobaer-io.vercel.app" target="_blank" rel="noopener noreferrer">MD Zobaer Hasan</a></p></div></footer>
<script src="/assets/app.js" defer></script>{social_bar()}
</body></html>"""


def rel_time(a):
    try:
        delta = datetime.now(timezone.utc) - dt(a).astimezone(timezone.utc)
        mins = int(delta.total_seconds() // 60)
        if mins < 2: return "Just now"
        if mins < 60: return f"{mins} min ago"
        hrs = mins // 60
        if hrs < 24: return f"{hrs} hour{'s' if hrs != 1 else ''} ago"
        if hrs < 48: return "Yesterday"
    except Exception:
        pass
    return fmt_date(a)

def meta_line(a):
    return f'<p class="meta"><span class="meta-time">{esc(rel_time(a))}</span> · {esc(fmt_time(a))} · Source: {esc(a["source_name"])} <span class="views" data-view-slug="{esc(a['slug'][:80])}" hidden><svg class="eye-ic" viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M1 12s4-7 11-7 11 7 11 7-4 7-11 7S1 12 1 12z"/><circle cx="12" cy="12" r="3"/></svg><span class="views-n"></span></span></p>'

def small_card(a):
    return f"""<article class="small-card"><a class="small-thumb" href="{art_url(a)}"><img src="{img_url(a)}" alt="{esc(a['alt'])}" width="96" height="72" loading="lazy" decoding="async"></a>
<div><p class="kicker"><a href="/category/{slugify(a['category'])}/">{esc(a['category'])}</a></p>
<h3><a href="{art_url(a)}">{esc(a['title'])}</a></h3>{meta_line(a)}</div></article>"""

def list_item(a):
    return f"""<article class="list-item"><p class="kicker"><a href="/category/{slugify(a['category'])}/">{esc(a['category'])}</a> · {esc(a['country'])}</p>
<h3><a href="{art_url(a)}">{esc(a['title'])}</a></h3>{meta_line(a)}</article>"""

def section_block(title, href, items):
    items = items[:4]
    if not items: return ""
    lead, rest = items[0], items[1:]
    return f"""<section class="section-block" aria-label="{esc(title)} news">
<div class="section-head"><h2><a href="{href}">{esc(title)}</a></h2><a class="section-more" href="{href}">More {esc(title)} news <span aria-hidden="true">›</span></a></div>
<div class="section-grid">{card(lead)}<div class="section-list">{''.join(list_item(a) for a in rest)}</div></div></section>"""


def card(a, eager=False):
    w,h = dims(a)
    return f"""<article class="card">
<a class="card-img" href="{art_url(a)}"><img src="{img_url(a)}" alt="{esc(a['alt'])}" width="{w}" height="{h}" loading="{'eager' if eager else 'lazy'}" decoding="async"><span class="card-badge">{esc(a['category'])}</span></a>
<div class="card-body"><p class="kicker"><a href="/category/{slugify(a['category'])}/">{esc(a['category'])}</a> · {esc(a['country'])}</p>
<h3><a href="{art_url(a)}">{esc(a['title'])}</a></h3><p class="card-dek">{esc(a['dek'])}</p>
{meta_line(a)}</div></article>"""

def trending_rail():
    items = "".join(f'<li><span class="trend-num">{i+1}</span><span class="trend-body"><span class="trend-term">{esc(t["term"].title())}</span><span class="trend-meta">{esc(t["geo"])} · {esc(t["bucket"])} searches</span></span></li>' for i,t in enumerate(TRENDING[:8]))
    return f"""<aside class="rail" aria-label="Trending on Google"><div class="rail-head"><h2>Trending on Google</h2></div>
<p class="rail-note">What America is searching for, checked hourly. Volumes are Google buckets — ranges, not exact counts.</p><ol class="trends">{items}</ol>
{ad_slot('rail')}
<div class="newsplan"><h2>How Pulswire works</h2><ul>
<li>Hourly Google Trends scan: USA, Canada, Australia, Japan, China</li>
<li>Every story: original words, named source, source link</li>
<li>No invented quotes, numbers or photos</li></ul>
<p><a href="/editorial-policy/">Read our editorial policy ›</a></p></div></aside>"""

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
    def by_cat(c): return [a for a in ART[5:] if a["category"]==c or a["country"]==c]  # lead not repeated
    world = [a for a in ART if a["country"] in ("Canada","Australia","Japan","China")]
    def hub_items(pat): return [a for a in ART if a["country"]=="USA" and re.search(pat,a["title"]+" "+" ".join(a["tags"]),re.I)]
    HUBS=[(slug,name,desc,hub_items(pat)) for slug,name,pat,desc in USA_HUBS]
    HUBS=[h for h in HUBS if len(h[3])>=3]
    why_band = "".join(f'<article class="why-card"><p class="kicker">{esc(a["category"])} · Why it matters</p><h3><a href="{art_url(a)}">{esc(a["title"])}</a></h3><p>{esc(a["why"])}</p></article>' for a in ART[1:4])
    home_body = f"""<main id="main" class="wrap">
<section class="hero-grid">
<article class="lead">
<p class="kicker lead-kicker"><span class="live-dot" aria-hidden="true"></span><a href="/category/{slugify(lead['category'])}/">{esc(lead['category'])}</a> · Top story</p>
<h1><a href="{art_url(lead)}">{esc(lead['title'])}</a></h1><p class="dek">{esc(lead['dek'])}</p>
<figure><a href="{art_url(lead)}"><img src="{img_url(lead)}" alt="{esc(lead['alt'])}" width="{lw}" height="{lh}" fetchpriority="high"></a>
<figcaption>{esc(lead['caption'])}</figcaption></figure>
{meta_line(lead)}
</article>
<div class="hero-stack" aria-label="More top stories"><h2 class="stack-title">Top stories</h2>{''.join(small_card(a) for a in rest[:4])}</div>
{trending_rail()}
</section>
<section class="latest-band" aria-label="Latest headlines">
<div class="section-head"><h2>Latest headlines</h2><a class="section-more" href="/category/top-stories/">All top stories <span aria-hidden="true">›</span></a></div>
<div class="latest-grid">{''.join(list_item(a) for a in rest[4:10])}</div></section>
{ad_slot('in_feed')}
<section class="hub-strip" aria-label="U.S. news hubs"><h2 class="sr">U.S. news hubs</h2>{''.join(f'<a class="hub-chip" href="/usa/{slug}/">{esc(name)} <span>{len(items)} stories</span></a>' for slug,name,desc,items in HUBS)}</section>
{section_block("USA", "/category/usa/", by_cat("USA"))}
{section_block("Tech", "/category/tech/", by_cat("Tech"))}
<section class="why-band" aria-label="Why it matters"><div class="section-head"><h2>Why it matters</h2></div>
<div class="why-grid">{why_band}</div></section>
{section_block("Business", "/category/business/", by_cat("Business"))}
{section_block("Sports", "/category/sports/", by_cat("Sports"))}
{section_block("Canada & World", "/country/global/", world)}
<section class="explain"><div><h2>How Pulswire works</h2>
<p>Pulswire checks Google Trends every hour for the United States first, then Canada, Australia, Japan and China. When a story is verified from a named source, AI rewrites it in original words, links the source, and publishes it at times U.S. readers are active. We do not copy article text, invent quotes, or present file photos as photos of an event.</p></div>
<div class="explain-links"><a href="/guides/">Evergreen guides &amp; explainers</a><a href="/editorial-policy/">Editorial policy</a><a href="/faq/">Frequently asked questions</a><a href="/e-paper/">Today's e-paper</a><a href="/rss.xml">RSS feed</a></div></section>
</main>"""
    page("/", f"{SITE} — U.S. News, World News, Tech, Business and Sports Updated Hourly",
         "Pulswire brings hourly U.S. news plus Canada, Australia, Japan and China coverage: politics, tech, business, sports, local news and weather, rewritten in original words with named sources.",
         home_body, extra_ld=[{"@type":"ItemList","itemListElement":[{"@type":"ListItem","position":i+1,"url":BASE+art_url(a),"name":a["title"]} for i,a in enumerate(ART[:10])]}], keywords="US news, breaking news, world news, Google Trends, Canada news, Australia news, Japan news, China news", preload_image=img_url(lead))

    # articles
    for a in ART:
        w,h = dims(a)
        def _rel_score(x):
            return (3*len(set(t.lower() for t in x["tags"]) & set(t.lower() for t in a["tags"]))
                    + (2 if x["category"]==a["category"] else 0) + (2 if x["country"]==a["country"]=="USA" else (1 if x["country"]==a["country"] else 0)))
        related = sorted([x for x in ART if x["slug"]!=a["slug"]], key=_rel_score, reverse=True)[:4]
        paras = "".join(f"<p>{esc(p)}</p>" for p in a["body"])
        # insert in-article ad after first paragraph
        parts = a["body"]
        def para(p):
            return f"<h2>{esc(p[3:].strip())}</h2>" if p.startswith("## ") else f"<p>{esc(p)}</p>"
        body_html = f"<p>{esc(parts[0])}</p>" + ad_slot("in_article") + "".join(para(p) for p in parts[1:])
        keys = "".join(f"<li>{esc(k)}</li>" for k in a["key_points"])
        tags = "".join(f'<li><a href="/tag/{slugify(t)}/">{esc(t)}</a></li>' if slugify(t) in TAG_PAGES
                       else f'<li><a href="/search/?q={urllib.parse.quote(t)}">{esc(t)}</a></li>' for t in a["tags"])
        hash_list = hashtags(a)
        share_text = urllib.parse.quote(a["title"] + " " + " ".join(hash_list))
        share_url = urllib.parse.quote(BASE + art_url(a), safe="")
        credit = f' <a href="{esc(a["credit_url"])}" rel="noopener">Photo source</a>.' if a.get("credit_url") else ""
        ld_article = {"@type":"NewsArticle","@id":BASE+art_url(a)+"#article","headline":a["title"],"description":a["dek"],
            "image":[{"@type":"ImageObject","url":abs_img(a),"width":w,"height":h,"caption":a["caption"]}],"datePublished":a["published"],"dateModified":a["published"],
            "author":{"@type":"Organization","@id":BASE+"/author/pulsewire-newsroom/#newsroom","name":SITE+" Newsroom","url":BASE+"/author/pulsewire-newsroom/"},"about":[{"@type":"Thing","name":t} for t in a["tags"][:4]],
            "publisher":{"@id":BASE+"/#organization"},"mainEntityOfPage":BASE+art_url(a),
            "articleSection":a["category"],"keywords":a.get("keywords",""),"inLanguage":"en-US",
            "isAccessibleForFree":True,"citation":a["source_url"],"thumbnailUrl":abs_img(a),"wordCount":sum(len(p.split()) for p in a["body"]),"speakable":{"@type":"SpeakableSpecification","cssSelector":["h1",".dek",".keypoints"]}}
        topic0 = a["tags"][0] if a["tags"] else a["category"]
        hub_links = "".join(f'<a href="/usa/{slug}/">{esc(name)}</a>' for slug,name,desc,items in HUBS
                            if a["country"]=="USA" and a in items)
        more_links = (f'<a href="/tag/{slugify(topic0)}/">More {esc(topic0)} news</a>' if slugify(topic0) in TAG_PAGES else "") + \
                     f'<a href="/category/{slugify(a["category"])}/">More {esc(a["category"])} news</a>' + \
                     f'<a href="/country/{slugify(a["country"])}/">{esc(a["country"])} edition</a>' + hub_links
        faq_items=[(f"What happened in the {topic0} story?", a["dek"]),
                   ("Why does this story matter?", a["why"]),
                   ("Where can I read the original reporting?",
                    f"This Pulswire brief is based on reporting by {a['source_name']}. The original source is linked at the end of the article so every detail can be verified.")]
        faq_html_art="".join(f"<section><h3>{esc(q)}</h3><p>{esc(ans)}</p></section>" for q,ans in faq_items)
        faq_ld={"@type":"FAQPage","mainEntity":[{"@type":"Question","name":q,"acceptedAnswer":{"@type":"Answer","text":ans}} for q,ans in faq_items]}
        usa_more=[x for x in ART if x["country"]=="USA" and x["slug"]!=a["slug"] and x not in related][:3] if a["country"]=="USA" else []
        body = f"""<main id="main" class="wrap article-wrap"><article class="story">
<nav class="crumbs" aria-label="Breadcrumb"><a href="/">Home</a> › <a href="/category/{slugify(a['category'])}/">{esc(a['category'])}</a> › <span>{esc(a['country'])}</span></nav>
<p class="kicker">{esc(a['category'])} · {esc(a['country'])} news</p>
<h1>{esc(a['title'])}</h1><p class="dek">{esc(a['dek'])}</p>
<div class="byline-row"><span class="byline-avatar" aria-hidden="true">PW</span><p class="byline">By <a href="/author/pulsewire-newsroom/"><strong>{esc(SITE)} Newsroom</strong></a><br><time datetime="{esc(a['published'])}">{fmt_date(a)}, {fmt_time(a)}</time> · {esc(rel_time(a))}</p><span class="views views-pill" data-view-hit="{esc(a['slug'][:80])}" hidden><svg class="eye-ic" viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M1 12s4-7 11-7 11 7 11 7-4 7-11 7S1 12 1 12z"/><circle cx="12" cy="12" r="3"/></svg><span class="views-n"></span>&nbsp;views</span></div>
<div class="story-tools"><button type="button" id="listen-btn">Listen to this story</button>
<button type="button" id="bookmark-btn" data-slug="{esc(a['slug'])}" data-title="{esc(a['title'])}">Save story</button>
<button type="button" id="share-btn" data-title="{esc(a['title'])}" data-text="{esc(' '.join(hash_list))}">Share</button>
<a class="share-link" target="_blank" rel="noopener" href="https://twitter.com/intent/tweet?text={share_text}&amp;url={share_url}">Post on X</a>
<a class="share-link" target="_blank" rel="noopener" href="https://www.facebook.com/sharer/sharer.php?u={share_url}">Facebook</a>
<a class="share-link" target="_blank" rel="noopener" href="https://wa.me/?text={share_text}%20{share_url}">WhatsApp</a></div>
<figure><img src="{img_url(a)}" alt="{esc(a['alt'])}" width="{w}" height="{h}" fetchpriority="high">
<figcaption>{esc(a['caption'])}{credit}</figcaption></figure>
<section class="keypoints" aria-label="Key points"><h2>Key points</h2><ul>{keys}</ul></section>
<div class="story-body">{body_html}</div>
<section class="why"><h2>Why it matters</h2><p>{esc(a['why'])}</p></section>
<p class="source">Source: <a href="{esc(a['source_url'])}" rel="noopener">{esc(a['source_name'])}</a>. This story was AI-written from the named source and rewritten in original words. Read the original reporting at the source link.</p>
<ul class="tags" aria-label="Topics">{tags}</ul>
<p class="hashtags">{esc(" ".join(hash_list))}</p>
<nav class="more-links" aria-label="More coverage">{more_links}</nav>
<section class="story-faq" aria-label="Questions and answers"><h2>{esc(topic0)}: questions and answers</h2>{faq_html_art}</section>
</article>{('<section aria-label="More U.S. news"><div class="section-head related-head"><h2>More U.S. news</h2><a class="section-more" href="/country/usa/">USA edition ›</a></div><div class="grid">'+''.join(card(x) for x in usa_more)+'</div></section>') if usa_more else ''}<section aria-label="Related stories"><div class="section-head related-head"><h2>Related stories</h2></div>
<div class="grid">{''.join(card(x) for x in related)}</div></section></main>"""
        page(art_url(a), f"{a['title']} | {SITE}", a["dek"], body, image=img_url(a), typ="article",
             keywords=a.get("keywords",""), active=a["category"], article=a, preload_image=img_url(a),
             extra_ld=[ld_article, faq_ld, breadcrumb([("Home","/"),(a["category"],f"/category/{slugify(a['category'])}/"),(a["title"],art_url(a))])])

    # category + country pages
    def listing(path, title, desc, items, active="", seo_title=None):
        if items:
            lead_l, rest_l = items[0], items[1:]
            lw2,lh2 = dims(lead_l)
            content = f"""<article class="listing-lead"><figure><a href="{art_url(lead_l)}"><img src="{img_url(lead_l)}" alt="{esc(lead_l['alt'])}" width="{lw2}" height="{lh2}" fetchpriority="high"></a>
<figcaption>{esc(lead_l['caption'])}</figcaption></figure><div><p class="kicker">{esc(lead_l['category'])} · {esc(lead_l['country'])}</p>
<h2><a href="{art_url(lead_l)}">{esc(lead_l['title'])}</a></h2><p class="dek">{esc(lead_l['dek'])}</p>{meta_line(lead_l)}</div></article>
<div class="listing-grid"><div class="grid grid-2">{''.join(card(a) for a in rest_l)}</div>{trending_rail()}</div>"""
        else:
            content = "<p class='empty-note'>No stories in this section yet. New verified stories are added hourly — check the <a href='/'>homepage</a> for the latest.</p>"
        body = f"""<main id="main" class="wrap"><div class="section-hero"><p class="kicker">Pulswire</p><h1>{esc(title)}</h1><p class="dek">{esc(desc)}</p></div>
{ad_slot('leaderboard')}{content}</main>"""
        page(path, seo_title or f"{title} | {SITE}", desc, body, active=active,
             extra_ld=[{"@type":"CollectionPage","@id":BASE+path+"#page","name":title,"description":desc,
                        "url":BASE+path,"inLanguage":"en-US","isPartOf":{"@id":BASE+"/#website"},
                        "publisher":{"@id":BASE+"/#organization"}},
                       breadcrumb([("Home","/"),(title,path)]),
                        {"@type":"ItemList","name":title,"itemListElement":[
                            {"@type":"ListItem","position":i+1,"url":BASE+art_url(x),"name":x["title"]}
                            for i,x in enumerate(items[:20])]}])
    for c in CATEGORIES:
        items = ART if c=="Top Stories" else [a for a in ART if a["category"]==c or a["country"]==c]
        listing(f"/category/{slugify(c)}/", f"{c} News",
                f"Latest {c} news from Pulswire, updated hourly from Google Trends and verified sources with original-word reporting and source links.",
                items, active=c, seo_title=f"{c} News Headlines, Updated Hourly | {SITE}")
    for c in COUNTRIES:
        items = ART if c=="Global" else [a for a in ART if a["country"]==c]
        listing(f"/country/{slugify(c)}/", f"{c} News",
                f"Latest news for readers in {c}: national, local, tech, business and sports stories updated hourly with named sources.",
                items, seo_title=f"{c} Edition — National, Local and Trending News | {SITE}")

    # USA topical hubs (real coverage only, >=3 stories)
    for slug,name,desc,items in HUBS:
        listing(f"/usa/{slug}/", name, desc, items, active="USA",
                seo_title=f"{name} News Headlines, Updated Hourly | {SITE}")

    # tag / topic pages (only topics with 2+ stories, to avoid thin pages)
    for tslug,(tname,titems) in sorted(TAG_PAGES.items()):
        listing(f"/tag/{tslug}/", f"{tname} News",
                f"Latest {tname} news and headlines from Pulswire: {len(titems)} verified stories, "
                f"updated hourly from Google Trends and named sources with original-word reporting.",
                titems, seo_title=f"{tname} News — Latest Headlines & Updates | {SITE}")

    # author / newsroom page (Google News byline transparency)
    author_body = f"""<main id="main" class="wrap narrow"><h1>{esc(SITE)} Newsroom</h1>
<p>The {esc(SITE)} Newsroom is an AI-assisted news desk. Every hour it checks Google Trends for the
United States, Canada, Australia, Japan and China, verifies stories from named sources, and rewrites
them in original words with a link to the original reporting. No invented quotes, numbers or photos;
file photos are labelled and credited.</p>
<p><a href="/editorial-policy/">Editorial policy</a> · <a href="/corrections/">Corrections policy</a> ·
<a href="/about/">About Pulswire</a> · <a href="/contact/">Contact</a></p>
<h2>Latest from the Newsroom</h2>{''.join(list_item(a) for a in ART[:10])}</main>"""
    page("/author/pulsewire-newsroom/", f"{SITE} Newsroom — Author | {SITE}",
         f"About the {SITE} Newsroom: how Pulswire verifies, rewrites and publishes hourly news from named sources.",
         author_body, extra_ld=[breadcrumb([("Home","/"),(SITE+" Newsroom","/author/pulsewire-newsroom/")]),
             {"@type":"ProfilePage","mainEntity":{"@type":"Organization",
              "@id":BASE+"/author/pulsewire-newsroom/#newsroom","name":SITE+" Newsroom",
              "url":BASE+"/author/pulsewire-newsroom/","parentOrganization":{"@id":BASE+"/#organization"}}}])

    # static pages
    for slug,title,desc,content in STATIC_PAGES:
        body = f"""<main id="main" class="wrap narrow"><h1>{esc(title)}</h1>{content}{ad_slot('in_article')}</main>"""
        extra = [breadcrumb([("Home","/"),(title,f"/{slug}/")])]
        if slug=="faq": extra.append(FAQ_LD)
        page(f"/{slug}/", f"{title} | {SITE}", desc, body, extra_ld=extra)

    # evergreen guides (supporting content, original general knowledge)
    if GUIDES:
        g_cards = "".join(
            f'<article class="guide-card"><p class="kicker">Guide</p><h2><a href="/guides/{g["slug"]}/">{esc(g["title"])}</a></h2><p>{esc(g["desc"])}</p></article>'
            for g in GUIDES)
        guides_body = f"""<main id="main" class="wrap"><div class="section-hero"><p class="kicker">Pulswire Guides</p><h1>Guides &amp; Explainers</h1><p class="dek">Evergreen backgrounders that stay useful after the headline fades: how trends, elections, rates, weather alerts and markets work, and how Pulswire verifies every story.</p></div><div class="guide-grid">{g_cards}</div></main>"""
        page("/guides/", f"Guides & Explainers | {SITE}",
             "Pulswire evergreen guides: Google Trends, U.S. elections, Federal Reserve decisions, hurricane safety, verifying breaking news, the NFL, AI terms, weather alerts, stock-market basics and how Pulswire verifies stories.",
             guides_body, extra_ld=[breadcrumb([("Home","/"),("Guides","/guides/")]),
                 {"@type":"CollectionPage","@id":BASE+"/guides/#page","name":"Pulswire Guides","url":BASE+"/guides/",
                  "inLanguage":"en-US","isPartOf":{"@id":BASE+"/#website"},"publisher":{"@id":BASE+"/#organization"}},
                 {"@type":"ItemList","name":"Pulswire Guides","itemListElement":[
                     {"@type":"ListItem","position":i+1,"url":BASE+f"/guides/{g['slug']}/","name":g["title"]}
                     for i,g in enumerate(GUIDES)]}])
        for g in GUIDES:
            secs = "".join(f"<h2>{esc(h)}</h2>" + "".join(f"<p>{esc(par)}</p>" for par in paras)
                           for h,paras in g["sections"])
            g_faq = "".join(f"<section><h3>{esc(q)}</h3><p>{esc(a)}</p></section>" for q,a in g.get("faq",[]))
            g_links = "".join(f'<a href="{esc(u)}">{esc(t)}</a>' for t,u in g.get("links",[]))
            others = "".join(f'<li><a href="/guides/{o["slug"]}/">{esc(o["title"])}</a></li>'
                             for o in GUIDES if o["slug"]!=g["slug"])[:0] or "".join(
                             f'<li><a href="/guides/{o["slug"]}/">{esc(o["title"])}</a></li>'
                             for o in [x for x in GUIDES if x["slug"]!=g["slug"]][:5])
            g_body = f"""<main id="main" class="wrap narrow"><nav class="crumbs" aria-label="Breadcrumb"><a href="/">Home</a> › <a href="/guides/">Guides</a> › <span>{esc(g["title"])}</span></nav><p class="kicker">Pulswire Guide</p><h1>{esc(g["title"])}</h1><p class="dek">{esc(g["desc"])}</p>{secs}<section class="story-faq" aria-label="Questions and answers"><h2>Questions and answers</h2>{g_faq}</section><nav class="more-links" aria-label="Related sections">{g_links}</nav><h2>More guides</h2><ul class="guide-more">{others}</ul></main>"""
            g_words = sum(len(par.split()) for _h,paras in g["sections"] for par in paras)
            page(f"/guides/{g['slug']}/", f"{g['title']} | {SITE}", g["desc"], g_body, typ="article",
                 keywords=", ".join([g["title"],"guide","explainer","Pulswire"]),
                 extra_ld=[{"@type":"Article","@id":BASE+f"/guides/{g['slug']}/#article","headline":g["title"],
                            "description":g["desc"],"mainEntityOfPage":BASE+f"/guides/{g['slug']}/",
                            "author":{"@type":"Organization","@id":BASE+"/author/pulsewire-newsroom/#newsroom",
                                      "name":SITE+" Newsroom","url":BASE+"/author/pulsewire-newsroom/"},
                            "publisher":{"@id":BASE+"/#organization"},"inLanguage":"en-US",
                            "isAccessibleForFree":True,"wordCount":g_words},
                           {"@type":"FAQPage","mainEntity":[{"@type":"Question","name":q,
                            "acceptedAnswer":{"@type":"Answer","text":a}} for q,a in g.get("faq",[])]},
                           breadcrumb([("Home","/"),("Guides","/guides/"),(g["title"],f"/guides/{g['slug']}/")])])

    # human HTML sitemap
    sm_sections = "".join(f'<li><a href="/category/{slugify(c)}/">{esc(c)} news</a></li>' for c in CATEGORIES)
    sm_countries = "".join(f'<li><a href="/country/{slugify(c)}/">{esc(c)} edition</a></li>' for c in COUNTRIES)
    sm_hubs = "".join(f'<li><a href="/usa/{slug}/">{esc(name)}</a></li>' for slug,name,desc,items in HUBS)
    sm_trust = "".join(f'<li><a href="{u}">{t}</a></li>' for t,u in [
        ("About us","/about/"),("Contact","/contact/"),("Editorial policy","/editorial-policy/"),
        ("Corrections","/corrections/"),("Privacy policy","/privacy-policy/"),("Terms of use","/terms/"),
        ("Disclaimer","/disclaimer/"),("Cookies policy","/cookies-policy/"),("FAQ","/faq/"),
        ("Guides & explainers","/guides/"),("Newsroom / author","/author/pulsewire-newsroom/"),
        ("Today's e-paper","/e-paper/"),("RSS feed","/rss.xml"),("XML sitemap","/sitemap.xml")])
    sm_guides = "".join(f'<li><a href="/guides/{g["slug"]}/">{esc(g["title"])}</a></li>' for g in GUIDES)
    sm_tags = "".join(f'<li><a href="/tag/{ts}/">{esc(tn)} news</a> ({len(ti)})</li>'
                      for ts,(tn,ti) in sorted(TAG_PAGES.items()))
    sm_latest = "".join(f'<li><a href="{art_url(a)}">{esc(a["title"])}</a> <span class="meta">{esc(fmt_date(a))} · {esc(a["category"])}</span></li>'
                        for a in ART[:50])
    sitemap_body = f"""<main id="main" class="wrap narrow"><h1>Sitemap</h1><p>Every main section of Pulswire in one place. For search engines, see the <a href="/sitemap.xml">XML sitemap</a> and <a href="/news-sitemap.xml">news sitemap</a>.</p><h2>Sections</h2><ul class="sitemap-list">{sm_sections}</ul><h2>Editions</h2><ul class="sitemap-list">{sm_countries}</ul><h2>U.S. hubs</h2><ul class="sitemap-list">{sm_hubs}</ul><h2>About &amp; trust</h2><ul class="sitemap-list">{sm_trust}</ul><h2>Guides</h2><ul class="sitemap-list">{sm_guides}</ul><h2>Topics</h2><ul class="sitemap-list">{sm_tags}</ul><h2>Latest articles</h2><ul class="sitemap-latest">{sm_latest}</ul></main>"""
    page("/sitemap/", f"Sitemap | {SITE}",
         "Pulswire sitemap: sections, editions, U.S. hubs, trust pages, guides, topics and the latest articles.",
         sitemap_body, extra_ld=[breadcrumb([("Home","/"),("Sitemap","/sitemap/")])])

    # e-paper
    ep_items = "".join(f'<article class="ep-item"><p class="kicker">{esc(a["category"])} · {esc(a["country"])}</p><h3><a href="{art_url(a)}">{esc(a["title"])}</a></h3><p>{esc(a["dek"])}</p></article>' for a in ART)
    lw,lh=dims(lead)
    ep = f"""<main id="main" class="wrap epaper"><p class="ep-date">{fmt_date(lead)} · Eastern Time edition</p>
<h1>{esc(SITE)} E-Paper</h1><article class="ep-lead"><h2><a href="{art_url(lead)}">{esc(lead['title'])}</a></h2><p class="dek">{esc(lead['dek'])}</p>
<img src="{img_url(lead)}" alt="{esc(lead['alt'])}" width="{lw}" height="{lh}"><figcaption>{esc(lead['caption'])}</figcaption></article>
<div class="ep-grid">{ep_items}</div><p><button type="button" onclick="window.print()">Print this edition</button></p></main>"""
    page("/e-paper/", f"Today's E-Paper | {SITE}", "The Pulswire daily e-paper: today's top U.S. and world stories in a print-friendly front-page edition.", ep)

    # search + saved (noindex)
    index_json = json.dumps([{"t":a["title"],"d":a["dek"],"u":art_url(a),"c":a["category"],"k":" ".join(a["tags"])} for a in ART])
    search_body = f"""<main id="main" class="wrap narrow"><h1>Search Pulswire</h1>
<form class="search" action="/search/" method="get" role="search"><label class="sr" for="q2">Search news</label><input id="q2" name="q" type="search" placeholder="Search news, topics, places"><button type="submit">Search</button></form>
<div id="search-results" aria-live="polite"></div>
<script type="application/json" id="search-index">{index_json}</script></main>"""
    page("/search/", f"Search | {SITE}", "Search Pulswire news stories.", search_body, noindex=True)
    saved_body = """<main id="main" class="wrap narrow"><h1>Saved stories</h1><div id="saved-list"><p>No saved stories yet. Use “Save story” on any article.</p></div></main>"""
    page("/saved/", f"Saved Stories | {SITE}", "Your saved Pulswire stories on this device.", saved_body, noindex=True)

    # 404
    nf = head(f"Page Not Found | {SITE}", "The page you requested could not be found on Pulswire.", "/404.html", noindex=True) + header() + \
         """<main id="main" class="wrap narrow"><h1>Page not found</h1><p>That page does not exist or has moved. Read the <a href="/">latest news</a> or browse <a href="/category/top-stories/">top stories</a>.</p></main>""" + footer()
    write("404.html", nf)

    write_feeds()
    print(f"Built {len(PAGES)} pages, {len(ART)} articles -> {DIST}")

def write_feeds():
    now = datetime.now(timezone.utc)
    urls = [p for p in PAGES if p not in ("/search/","/saved/")]
    def lastmod(p):
        for a in ART:
            if art_url(a)==p: return a["published"]
        if p.startswith("/tag/") and p.split("/")[2] in TAG_PAGES:
            return TAG_PAGES[p.split("/")[2]][1][0]["published"][:10]
        return ART[0]["published"][:10]
    sm = ['<?xml version="1.0" encoding="UTF-8"?>','<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">']
    for p in urls:
        pri = "1.0" if p=="/" else ("0.9" if p.startswith("/news/") else ("0.6" if p.startswith(("/tag/","/author/")) else "0.7"))
        freq = "hourly" if p=="/" or p.startswith(("/news/","/category/","/country/")) else "daily"
        img = ""
        for a in ART:
            if art_url(a)==p: img = f"<image:image><image:loc>{xesc(abs_img(a))}</image:loc><image:title>{xesc(a['title'])}</image:title><image:caption>{xesc(a['caption'])}</image:caption></image:image>"
        sm.append(f"<url><loc>{xesc(BASE+p)}</loc><lastmod>{lastmod(p)}</lastmod><changefreq>{freq}</changefreq><priority>{pri}</priority>{img}</url>")
    sm.append("</urlset>"); write("sitemap.xml","\n".join(sm))
    # news sitemap: articles from last 2 days (Google News rule)
    recent = [a for a in ART if dt(a) >= now - timedelta(days=2)]
    ns = ['<?xml version="1.0" encoding="UTF-8"?>','<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:news="http://www.google.com/schemas/sitemap-news/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">']
    for a in recent:
        ns.append(f"<url><loc>{xesc(BASE+art_url(a))}</loc><image:image><image:loc>{xesc(abs_img(a))}</image:loc><image:title>{xesc(a['title'])}</image:title></image:image><news:news><news:publication><news:name>{xesc(SITE)}</news:name><news:language>en</news:language></news:publication><news:publication_date>{xesc(a['published'])}</news:publication_date><news:title>{xesc(a['title'])}</news:title></news:news></url>")
    ns.append("</urlset>"); write("news-sitemap.xml","\n".join(ns))
    # rss
    items=""
    for a in ART:
        cats = "".join(f"<category>{xesc(t)}</category>" for t in a["tags"])
        items += (f"<item><title>{xesc(a['title'])}</title><link>{xesc(BASE+art_url(a))}</link>"
                  f"<guid isPermaLink='true'>{xesc(BASE+art_url(a))}</guid><description>{xesc(a['dek'])}</description>"
                  f"{cats}<dc:creator>{xesc(SITE)} Newsroom</dc:creator><pubDate>{format_datetime(dt(a))}</pubDate>"
                  f"<media:content url='{xesc(abs_img(a))}' medium='image' type='image/jpeg'/>"
                  f"<enclosure url='{xesc(abs_img(a))}' type='image/jpeg'/></item>")
    write("rss.xml", f"""<?xml version="1.0" encoding="UTF-8"?><rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:media="http://search.yahoo.com/mrss/"><channel><title>{xesc(SITE)}</title><link>{BASE}/</link><atom:link href="{BASE}/rss.xml" rel="self" type="application/rss+xml"/><description>{xesc(cfg['tagline'])}</description><language>en-us</language><lastBuildDate>{format_datetime(now)}</lastBuildDate><ttl>60</ttl>{items}</channel></rss>""")
    bots = ["Googlebot","Bingbot","GPTBot","ClaudeBot","PerplexityBot","OAI-SearchBot","Google-Extended","CCBot","Applebot"]
    robots = "\n".join([f"User-agent: {b}\nAllow: /" for b in bots] +
        [f"\nUser-agent: *\nAllow: /\nDisallow: /search/\nDisallow: /saved/\n\nSitemap: {BASE}/sitemap.xml\nSitemap: {BASE}/news-sitemap.xml\n"])
    write("robots.txt", robots)
    headlines = "\n".join(f"- [{a['title']}]({BASE}{art_url(a)}): {a['dek']}" for a in ART[:10])
    write("llms.txt", f"""# {SITE}
> {cfg['tagline']} English-language AI news site for the USA first, plus Canada, Australia, Japan and China. Stories are rewritten in original words from named sources and linked for verification. Updated hourly from Google Trends.

## Sections
- [Top Stories]({BASE}/category/top-stories/)
- [USA]({BASE}/category/usa/) - [Canada]({BASE}/category/canada/) - [Australia]({BASE}/category/australia/) - [Japan]({BASE}/category/japan/) - [China]({BASE}/category/china/)
- [Tech]({BASE}/category/tech/) - [Business]({BASE}/category/business/) - [Sports]({BASE}/category/sports/) - [Local]({BASE}/category/local/) - [Weather]({BASE}/category/weather/)
- USA hubs: [U.S. Politics]({BASE}/usa/politics/) - [U.S. Economy]({BASE}/usa/economy/) - [U.S. Technology & AI]({BASE}/usa/technology/) - [U.S. Sports]({BASE}/usa/sports/)
- [E-Paper]({BASE}/e-paper/) - [FAQ]({BASE}/faq/) - [Editorial policy]({BASE}/editorial-policy/)
- [Guides & explainers]({BASE}/guides/) - [Sitemap]({BASE}/sitemap/) - [Disclaimer]({BASE}/disclaimer/) - [Cookies policy]({BASE}/cookies-policy/)

## Popular topics
{chr(10).join(f"- [{t} news]({BASE}/tag/{slugify(t)}/)" for t,_ in POPULAR_TAGS)}

## About / trust
- [Newsroom / author]({BASE}/author/pulsewire-newsroom/) - [Editorial policy]({BASE}/editorial-policy/) - [Corrections]({BASE}/corrections/)
- Sitemaps: {BASE}/sitemap.xml , {BASE}/news-sitemap.xml ; RSS: {BASE}/rss.xml

## Latest headlines
{headlines}
""")
    if cfg.get("indexnow_key"): write(cfg["indexnow_key"]+".txt", cfg["indexnow_key"]+"\n")
    # ads.txt
    if ADS_ID:
        pub = ADS_ID.replace("ca-","")
        write("ads.txt", f"google.com, {pub}, DIRECT, f08c47fec0942fa0\n")
    else:
        write("ads.txt", "# Pulswire ads.txt\n# Add your Google AdSense publisher line here after approval, for example:\n# google.com, pub-XXXXXXXXXXXXXXXX, DIRECT, f08c47fec0942fa0\n# Then set adsense_client_id in config.json and rebuild. See ADS-SETUP.md.\n")

FAQS=[
("What is Pulswire?","Pulswire is an English-language AI news website for readers in the United States first, plus Canada, Australia, Japan and China. It checks Google Trends every hour, verifies stories from named sources, rewrites them in original words, and publishes with source links so readers can check the original reporting themselves."),
("How does Pulswire choose which stories to publish?","Every hour Pulswire scans Google Trends for the USA, Canada, Australia, Japan and China, then matches rising searches against reputable news sources. A story is published only when the underlying facts can be verified from a named source. Search volume is reported in Google's buckets, never as invented exact counts."),
("Is Pulswire content written by AI?","Yes, stories are AI-written from named sources and rewritten in original words rather than copied. Each article names its source and links to the original reporting. File photos are labelled and credited, and are never presented as photographs of the event itself. Corrections are published openly when errors are found."),
("How often is Pulswire updated?","Pulswire checks Google Trends every hour and publishes three trend-led stories every hour, 72 stories a day, each on a different trending topic and each verified from a named source. The homepage, category pages, RSS feed and sitemaps are regenerated with every update."),
("Which countries and topics does Pulswire cover?","Coverage is USA-first, with dedicated editions for Canada, Australia, Japan and China. Sections include national news, local news, technology, business, sports, entertainment and weather. Readers can browse by country, by category, search the archive, save stories on their device, listen to articles, or read the daily e-paper edition."),
("How can I advertise on Pulswire?","Advertisers can reach Pulswire readers in the USA, Canada, Australia, Japan and China through clearly labelled advertisement slots on the homepage, article pages and section pages. Use the contact page to ask about placements. Pulswire never runs fake third-party ads or disguises advertising as editorial content."),
]
FAQ_LD={"@type":"FAQPage","mainEntity":[{"@type":"Question","name":q,"acceptedAnswer":{"@type":"Answer","text":a}} for q,a in FAQS]}
faq_html="".join(f"<section><h2>{esc(q)}</h2><p>{esc(a)}</p></section>" for q,a in FAQS)

STATIC_PAGES=[
("about","About Pulswire","About Pulswire: an hourly AI news site for the USA, Canada, Australia, Japan and China, rewritten in original words from named sources.",
 "<p>Pulswire is an English-language news website built for readers in the United States first, with dedicated coverage for Canada, Australia, Japan and China. Pulswire is published by MD Zobaer Hasan. It was founded in December 2026 to answer a simple question: what is America searching for right now, and what is actually true about it?</p><h2>What we publish</h2><p>National and local U.S. news, technology, business, sports, entertainment and weather, plus the stories rising in Canada, Australia, Japan and China. Every hour we check Google Trends, verify the underlying story from a named source, and rewrite it in original words with a link to the original reporting.</p><h2>Our promise</h2><p>No copied article text. No invented quotes, numbers, reader counts or testimonials. File photos are labelled and credited. When we get something wrong, we correct it openly on our <a href='/corrections/'>corrections page</a>.</p><h2>Publisher</h2><p>Pulswire is published by <strong>MD Zobaer Hasan</strong>, a civil engineering student and software developer from Bangladesh. He founded Pulswire in December 2026 and runs it as a small, AI-assisted newsroom: stories are AI-written from named sources under our <a href='/editorial-policy/'>editorial policy</a>, rewritten in original words and linked for verification. He is not a career journalist and does not claim to be one; the site's trust model rests on named sources, labelled file photos and open corrections rather than on personal credentials. Readers can reach the publisher and newsroom at <a href='mailto:zobaer.cv@gmail.com'>zobaer.cv@gmail.com</a> or through the <a href='/contact/'>contact page</a>, and follow Pulswire on <a href='https://www.facebook.com/profile.php?id=61597705023092' target='_blank' rel='noopener noreferrer'>Facebook</a>. Evergreen explainers are collected in our <a href='/guides/'>guides section</a>.</p>"),
("editorial-policy","Editorial Policy","Pulswire editorial policy: original-word AI rewriting, named sources, labelled file photos, no invented facts, and open corrections.",
 "<h2>Original words, named sources</h2><p>Every Pulswire story is written from a named source and rewritten in original words. We do not copy sentences from other publishers, and every article links to its source so readers can verify the reporting. Facts we cannot verify are not published.</p><h2>Numbers and search data</h2><p>Google Trends volumes are reported in Google's own buckets, such as 500K+, which are ranges rather than exact counts. We never invent statistics, quotes, view counts or reader numbers.</p><h2>Photos</h2><p>Photographs are realistic file photos that illustrate a story's subject. Captions label them as file or illustrative photos and credit the source page. We never present a stock or file photo as a photograph of the event itself.</p><h2>AI disclosure</h2><p>Stories are AI-written under the rules on this page. Advertising is always labelled Advertisement and is never disguised as editorial content.</p>"),
("privacy-policy","Privacy Policy","Pulswire privacy policy, including Google AdSense advertising cookies, analytics, bookmarks and newsletter data.",
 "<h2>What we collect</h2><p>Pulswire is a static news website. Bookmarks and newsletter signups are stored in your own browser on your device until our mailing service launches; they are not sent to us. We do not ask for accounts or passwords.</p><h2>Advertising and cookies</h2><p>When Google AdSense is enabled on this site, Google and its partners may use cookies, including the DoubleClick cookie, to serve ads based on your prior visits to this and other websites. You can opt out of personalised advertising through Google Ads Settings, and control cookies in your browser settings. Ad slots are always labelled Advertisement.</p><h2>Analytics</h2><p>We use Google Analytics 4 to understand in aggregate which sections readers use and which countries they read from. Google may set cookies for this measurement. We do not sell personal information.</p><h2>Third-party advertising</h2><p>When third-party ad networks are enabled, they may set cookies to measure and personalise advertising. Ad slots are labelled Advertisement, and advertising never influences editorial coverage.</p><h2>View counts</h2><p>Article pages show a public view count. Counts are stored by a third-party counter service (Abacus, abacus.jasoncameron.dev), which receives the article address slug when a story is opened so it can increment and return the total. The counter stores only the aggregate number of views per article; we do not sell personal information, and view counts are never inflated or invented.</p><h2>Your choices</h2><p>You can clear bookmarks and signup data at any time by clearing your browser site data. Questions can be sent through the <a href='/contact/'>contact page</a>.</p>"),
("terms","Terms of Use","Pulswire terms of use for readers, including content ownership, source links and advertising.",
 "<p>By reading Pulswire you agree to these terms. Articles are original-word summaries written from named sources; the underlying reporting belongs to those sources, which we link on every story. You may share links to our articles freely. Do not republish full article text as your own.</p><p>News changes quickly. We work to verify facts before publishing and correct errors openly, but we cannot guarantee that every developing story is complete at the moment you read it. Always check the linked source for the latest official information, especially for safety, health and financial decisions.</p><p>Advertisements are labelled and are the responsibility of the advertiser. Pulswire is not responsible for third-party websites reached through source or advertisement links.</p>"),
("contact","Contact Pulswire","Contact Pulswire for news tips, corrections and advertising enquiries.",
 "<p>For corrections, please include the article headline and what should change, with a source we can verify. For advertising, tell us which audience and section you want to reach: USA, Canada, Australia, Japan or China.</p><p>Email the newsroom at <a href='mailto:zobaer.cv@gmail.com'>zobaer.cv@gmail.com</a>. Readers can also follow new stories through the <a href='/rss.xml'>RSS feed</a> and the daily <a href='/e-paper/'>e-paper</a>.</p>"),
("corrections","Corrections Policy","How Pulswire corrects errors: open corrections, updated timestamps and source verification.",
 "<p>When Pulswire publishes something wrong, we correct the article, note what changed, and keep the source link visible so readers can check. Developing stories are labelled as such in the text, and unconfirmed details are described as unconfirmed rather than stated as fact.</p><p>To request a correction, use the <a href='/contact/'>contact page</a> with the headline and a verifiable source. Search-volume figures are Google Trends buckets; if a bucket is misreported, that is treated as an error and corrected like any other.</p>"),
("disclaimer","Disclaimer","Pulswire disclaimer: general information only, developing stories, source links, file photos, advertising and external links.",
 "<p>The information published on Pulswire is for general information purposes only. Stories are AI-written summaries of reporting by named sources, rewritten in original words and linked so readers can check the original reporting. News develops quickly, and details in early reporting may be revised by the source; always check the linked source for the latest official information before acting on a story.</p><h2>Not professional advice</h2><p>Nothing on Pulswire is medical, legal, financial, investment or safety advice for your personal situation. Weather, health, money and legal stories are general information; for decisions affecting you, consult the relevant official authority or a qualified professional, and follow instructions from local emergency officials in any emergency.</p><h2>Accuracy and corrections</h2><p>We work to verify facts from named sources before publishing and to correct errors openly under our <a href='/corrections/'>corrections policy</a>, but we cannot guarantee that every developing story is complete or free of error at the moment you read it. Search-interest figures are Google Trends buckets, which are ranges rather than exact counts.</p><h2>Photos and external links</h2><p>Photographs are labelled, credited file photos illustrating a story's subject; they are not presented as photographs of the event itself. Pulswire links to source publishers and other external websites for verification and further reading; we are not responsible for the content, accuracy or privacy practices of those third-party sites.</p><h2>Advertising</h2><p>Advertisements, when shown, are labelled Advertisement, are the responsibility of the advertiser, and do not influence editorial coverage. See our <a href='/privacy-policy/'>privacy policy</a> and <a href='/cookies-policy/'>cookies policy</a> for how advertising and analytics technologies work on this site.</p>"),
("cookies-policy","Cookies Policy","Pulswire cookies and similar technologies: analytics, advertising cookies when ads are enabled, view counter and your choices.",
 "<p>This page explains the cookies and similar technologies used on Pulswire, honestly and in full. No advertising is currently running on Pulswire: ad slots are switched off, so no ad-network cookies are being set today. The sections below describe what is active now and what would change if advertising is enabled later.</p><h2>Analytics cookies (active)</h2><p>We use Google Analytics 4 to understand in aggregate which sections readers use and which countries they read from. Google may set cookies for this measurement. We do not sell personal information, and analytics data is used in aggregate rather than to identify individual readers.</p><h2>Advertising cookies (not currently active)</h2><p>When Google AdSense or another ad network is enabled on this site, Google and its partners may use cookies, including the DoubleClick cookie, to serve ads based on your prior visits to this and other websites, and to measure ad performance. You can opt out of personalised advertising through Google Ads Settings. Ad slots are always labelled Advertisement. Until ads are enabled, no such cookies are set by Pulswire.</p><h2>View counter and on-device storage</h2><p>Article pages show a public view count stored by a third-party counter service (Abacus), which receives the article slug when a story is opened so it can increment and return the total. Bookmarks, saved stories, theme choice and newsletter signups are stored in your own browser on your device; they are not sent to us.</p><h2>Your choices</h2><p>You can block or delete cookies in your browser settings, clear on-device site data at any time, and use Google Ads Settings to control personalised advertising. Blocking cookies will not prevent you reading Pulswire. Questions can be sent through the <a href='/contact/'>contact page</a>; see also our <a href='/privacy-policy/'>privacy policy</a>.</p>"),
("faq","Frequently Asked Questions","Answers about Pulswire: hourly Google Trends updates, AI-written original-word stories, countries covered and advertising.",faq_html),
]

CSS="""
:root{--navy:#0a1f44;--navy2:#122c5c;--red:#c8102e;--red-dark:#a30d26;--ink:#14181f;--muted:#5b6472;--line:#dfe3ea;--bg:#fff;--soft:#f4f6fa;--card:#fff;--gold:#c9a227;--shadow:0 2px 10px rgba(10,31,68,.08)}
[data-theme=dark]{--ink:#eef1f6;--muted:#a7b0bf;--line:#2a3446;--bg:#0c1220;--soft:#131c2e;--card:#111a2c;--shadow:0 2px 10px rgba(0,0,0,.35)}
*{box-sizing:border-box}html{scroll-behavior:smooth;overflow-x:clip}
body{margin:0;overflow-x:clip;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;color:var(--ink);background:var(--bg);line-height:1.55;-webkit-font-smoothing:antialiased}
a{color:inherit}.wrap{max-width:1240px;margin:0 auto;padding:0 16px}
.sr{position:absolute;left:-9999px}.skip{position:absolute;left:-9999px}.skip:focus{left:8px;top:8px;background:var(--navy);color:#fff;padding:8px;z-index:99}
img{max-width:100%}
/* top bar */
.topbar{background:var(--navy);color:#dbe4f5;font-size:.82rem}
.topbar-in{display:flex;gap:16px;align-items:center;min-height:42px;flex-wrap:wrap;padding-top:4px;padding-bottom:4px}
.topbar-date{font-weight:600;color:#fff;white-space:nowrap}
.topbar-live{display:flex;align-items:center;gap:7px;white-space:nowrap}
.live-dot{width:8px;height:8px;border-radius:50%;background:#ff3b57;display:inline-block;flex:none;animation:pulse 1.6s infinite}
@keyframes pulse{0%{box-shadow:0 0 0 0 rgba(255,59,87,.55)}70%{box-shadow:0 0 0 7px rgba(255,59,87,0)}100%{box-shadow:0 0 0 0 rgba(255,59,87,0)}}
.countries{display:flex;gap:2px;margin-left:auto;flex-wrap:wrap;align-items:center}
.editions-label{text-transform:uppercase;letter-spacing:.1em;font-size:.68rem;color:#93a7cc;margin-right:4px}
.topbar a{color:#dbe4f5;text-decoration:none;padding:8px 7px;border-radius:6px}
.topbar a:hover{background:rgba(255,255,255,.12);color:#fff}
#theme-btn{min-height:38px;background:transparent;border:1px solid #47608f;color:#fff;border-radius:999px;padding:5px 14px;cursor:pointer;font-weight:600}
#theme-btn:hover{background:rgba(255,255,255,.12)}
/* masthead */
.masthead{border-bottom:1px solid var(--line);padding:20px 0 16px;background:var(--bg)}
.masthead-in{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:20px}
.masthead-note{color:var(--muted);font-size:.85rem;line-height:1.45;margin:0;border-left:3px solid var(--red);padding-left:10px}
.masthead-center{text-align:center}
.brand{display:inline-flex;align-items:center;gap:13px;text-decoration:none}
.brand-mark{background:linear-gradient(135deg,var(--navy),var(--navy2));color:#fff;font-weight:800;border-radius:10px;padding:11px 13px;letter-spacing:.5px;font-size:1.05rem;box-shadow:var(--shadow)}
.brand-name{font-family:Georgia,"Times New Roman",serif;font-size:2.6rem;font-weight:800;color:var(--navy);letter-spacing:-.5px;line-height:1}
[data-theme=dark] .brand-name{color:#fff}
.brand-name em{color:var(--red);font-style:normal}
.tagline{color:var(--muted);margin:7px 0 0;font-size:.95rem}
.masthead-right{display:flex;flex-direction:column;align-items:flex-end;gap:9px}
.search{display:flex;gap:0}
.search input{min-height:44px;padding:10px 14px;border:1px solid var(--line);border-right:0;border-radius:999px 0 0 999px;background:var(--card);color:var(--ink);min-width:0;width:180px;font-size:.95rem}
.search input:focus{outline:2px solid var(--red);outline-offset:-1px}
.search button{min-height:44px;background:var(--red);color:#fff;border:0;border-radius:0 999px 999px 0;padding:10px 18px;font-weight:700;cursor:pointer}
.search button:hover{background:var(--red-dark)}
.epaper-link{font-size:.88rem;font-weight:700;color:var(--navy);text-decoration:none;border-bottom:2px solid var(--gold);padding-bottom:2px}
[data-theme=dark] .epaper-link{color:#fff}
/* nav */
.mainnav{background:var(--navy);position:sticky;top:0;z-index:50;box-shadow:0 2px 8px rgba(10,31,68,.25)}
.nav-in{display:flex;gap:2px;overflow-x:auto;scrollbar-width:none;-webkit-overflow-scrolling:touch}
.nav-in::-webkit-scrollbar{display:none}
.mainnav a{color:#e8eefb;text-decoration:none;padding:13px 12px;white-space:nowrap;font-weight:700;font-size:.9rem;text-transform:uppercase;letter-spacing:.04em;min-height:48px;display:flex;align-items:center;border-bottom:3px solid transparent}
.mainnav a:hover{background:rgba(255,255,255,.1);color:#fff}
.mainnav a.active{background:var(--red);color:#fff;border-bottom-color:var(--gold)}
/* ticker */
.ticker{background:var(--soft);border-bottom:1px solid var(--line);overflow:hidden}
.ticker-in{display:flex;gap:14px;align-items:center;min-height:46px}
.ticker-label{background:var(--red);color:#fff;text-transform:uppercase;font-size:.75rem;letter-spacing:.1em;padding:5px 12px;border-radius:4px;flex:none}
.ticker-viewport{overflow:hidden;flex:1;mask-image:linear-gradient(90deg,transparent,#000 24px,#000 calc(100% - 24px),transparent)}
.ticker-track{display:inline-flex;gap:18px;white-space:nowrap;animation:ticker 55s linear infinite;padding:6px 0}
.ticker:hover .ticker-track{animation-play-state:paused}
@keyframes ticker{from{transform:translateX(0)}to{transform:translateX(-50%)}}
@media(prefers-reduced-motion:reduce){.ticker-track{animation:none}.live-dot{animation:none}}
.ticker-track a{text-decoration:none;font-weight:600;font-size:.92rem}
.ticker-track a:hover{color:var(--red);text-decoration:underline}
.ticker-dot{color:var(--red);font-size:.55rem;align-self:center}
/* ads */
.ad{margin:18px 0;text-align:center;overflow:hidden}
.ad iframe{max-width:100%}
.ad-wide{display:none}@media(min-width:780px){.ad-wide{display:block}}
.ad-label{display:block;font-size:.65rem;letter-spacing:.16em;text-transform:uppercase;color:var(--muted);margin-bottom:6px}
.house-ad{display:block;border:1px dashed var(--line);border-radius:12px;padding:18px;text-decoration:none;background:var(--soft)}
.house-ad strong{display:block;font-family:Georgia,serif;font-size:1.2rem;color:var(--navy)}
[data-theme=dark] .house-ad strong{color:#fff}
.house-ad span{color:var(--muted)}
/* type */
.kicker{color:var(--red);font-weight:800;text-transform:uppercase;font-size:.74rem;letter-spacing:.09em;margin:0 0 6px}
.kicker a{text-decoration:none}.kicker a:hover{text-decoration:underline}
h1{font-family:Georgia,"Times New Roman",serif;font-size:2.5rem;line-height:1.1;margin:.15em 0;letter-spacing:-.3px}
h1 a,h2 a,h3 a{text-decoration:none}
h1 a:hover,h2 a:hover,h3 a:hover{color:var(--red)}
.dek{font-size:1.13rem;color:var(--muted);line-height:1.5}
figure{margin:14px 0}figure img,.lead img,.ep-lead img{width:100%;height:auto;border-radius:12px;display:block}
figcaption{font-size:.83rem;color:var(--muted);margin-top:7px;line-height:1.45}
.meta,.byline{color:var(--muted);font-size:.86rem;margin:8px 0 0}
.meta-time{color:var(--red);font-weight:700}
/* hero */
.hero-grid{display:grid;grid-template-columns:minmax(0,5fr) minmax(0,3fr) minmax(0,3fr);gap:26px;margin-top:24px;padding-bottom:24px;border-bottom:1px solid var(--line)}
.lead-kicker{display:flex;align-items:center;gap:8px}
.lead h1{font-size:2.55rem}
.lead figure img{aspect-ratio:16/9;object-fit:cover}
.hero-stack{display:flex;flex-direction:column}
.stack-title{font-family:Georgia,serif;font-size:1.15rem;margin:0 0 4px;padding-bottom:8px;border-bottom:3px solid var(--navy)}
[data-theme=dark] .stack-title{border-bottom-color:#fff}
.small-card{display:grid;grid-template-columns:96px 1fr;gap:13px;padding:14px 0;border-bottom:1px solid var(--line)}
.small-card:last-child{border-bottom:0}
.small-thumb img{width:96px;height:72px;object-fit:cover;border-radius:8px;display:block}
.small-card h3{font-family:Georgia,serif;font-size:1.02rem;line-height:1.28;margin:2px 0 4px}
.small-card .meta{font-size:.8rem}
/* rail */
.rail{height:fit-content;background:var(--soft);border:1px solid var(--line);border-radius:14px;padding:18px}
.rail-head h2{font-family:Georgia,serif;font-size:1.25rem;margin:0;padding-bottom:9px;border-bottom:3px solid var(--red)}
.rail-note{color:var(--muted);font-size:.84rem;line-height:1.5}
.trends{list-style:none;padding:0;margin:6px 0}
.trends li{display:flex;gap:13px;align-items:flex-start;padding:10px 0;border-bottom:1px solid var(--line)}
.trends li:last-child{border-bottom:0}
.trend-num{font-family:Georgia,serif;font-size:1.7rem;font-weight:800;color:var(--red);line-height:1;min-width:30px;text-align:center}
.trend-body{display:flex;flex-direction:column}
.trend-term{font-weight:700;line-height:1.3}
.trend-meta{color:var(--muted);font-size:.83rem}
.newsplan{border-top:1px solid var(--line);margin-top:14px;padding-top:14px}
.newsplan h2{font-family:Georgia,serif;font-size:1.1rem;margin:0 0 8px}
.newsplan ul{margin:0;padding-left:18px;color:var(--muted);font-size:.9rem;line-height:1.6}
.newsplan a{color:var(--red);font-weight:700;text-decoration:none}
/* sections */
.section-head{display:flex;align-items:baseline;justify-content:space-between;gap:16px;border-bottom:3px solid var(--navy);margin:30px 0 18px;padding-bottom:8px}
[data-theme=dark] .section-head{border-bottom-color:#fff}
.section-head h2{font-family:Georgia,serif;font-size:1.65rem;margin:0;position:relative}
.section-head h2::before{content:"";position:absolute;left:0;bottom:-11px;width:64px;height:3px;background:var(--red)}
.section-more{color:var(--red);font-weight:700;text-decoration:none;white-space:nowrap;font-size:.92rem}
.section-more:hover{text-decoration:underline}
.section-grid{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,3fr);gap:24px}
.section-list{display:flex;flex-direction:column}
.list-item{padding:13px 0;border-bottom:1px solid var(--line)}
.list-item:first-child{padding-top:2px}
.list-item:last-child{border-bottom:0}
.list-item h3{font-family:Georgia,serif;font-size:1.13rem;line-height:1.3;margin:3px 0 4px}
.latest-grid{display:grid;grid-template-columns:1fr 1fr;gap:0 34px}
/* cards */
.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:20px}
.grid-2{grid-template-columns:1fr 1fr}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;overflow:hidden;display:flex;flex-direction:column;transition:transform .18s ease,box-shadow .18s ease}
.card:hover{transform:translateY(-3px);box-shadow:var(--shadow)}
.card-img{position:relative;display:block}
.card-img img{width:100%;aspect-ratio:16/9;object-fit:cover;display:block}
.card-badge{position:absolute;left:10px;bottom:10px;background:var(--red);color:#fff;font-size:.68rem;font-weight:800;text-transform:uppercase;letter-spacing:.08em;padding:4px 9px;border-radius:4px}
.card-body{padding:15px 16px 16px;display:flex;flex-direction:column;flex:1}
.card h3{font-family:Georgia,serif;font-size:1.22rem;margin:.25em 0;line-height:1.28}
.card-dek{color:var(--muted);font-size:.94rem;line-height:1.5;margin:4px 0 8px;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.card .meta{margin-top:auto;padding-top:8px;border-top:1px solid var(--line)}
/* why band */
.why-band{background:var(--navy);border-radius:16px;padding:6px 24px 24px;margin-top:34px;color:#e8eefb}
.why-band .section-head{border-bottom-color:rgba(255,255,255,.35)}
.why-band .section-head h2{color:#fff}
.why-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:22px}
.why-card{border-top:3px solid var(--gold);padding-top:13px}
.why-card h3{font-family:Georgia,serif;font-size:1.15rem;line-height:1.3;margin:4px 0 8px;color:#fff}
.why-card h3 a:hover{color:#ffd9de}
.why-card p:last-child{color:#c3d0e8;font-size:.94rem;line-height:1.6;margin:0}
/* explain */
.explain{display:grid;grid-template-columns:2fr 1fr;gap:26px;background:var(--soft);border:1px solid var(--line);border-radius:16px;padding:24px;margin:34px 0 6px}
.explain h2{font-family:Georgia,serif;margin:0 0 9px;font-size:1.4rem}
.explain p{color:var(--muted);line-height:1.65;margin:0}
.explain-links{display:flex;flex-direction:column;gap:10px;justify-content:center}
.explain-links a{font-weight:700;color:var(--navy);text-decoration:none;border:1px solid var(--line);background:var(--card);border-radius:10px;padding:11px 15px}
[data-theme=dark] .explain-links a{color:#fff}
.explain-links a:hover{border-color:var(--red);color:var(--red)}
/* listing */
.section-hero{background:linear-gradient(120deg,var(--navy),var(--navy2));color:#fff;border-radius:16px;padding:28px 30px;margin-top:22px}
.section-hero h1{color:#fff;font-size:2.3rem;margin:2px 0 6px}
.section-hero .dek{color:#c3d0e8;margin:0;max-width:760px}
.section-hero .kicker{color:#ffb3bc}
.listing-lead{display:grid;grid-template-columns:minmax(0,3fr) minmax(0,2fr);gap:26px;align-items:center;margin:24px 0;padding-bottom:24px;border-bottom:1px solid var(--line)}
.listing-lead figure{margin:0}
.listing-lead figure img{aspect-ratio:16/9;object-fit:cover}
.listing-lead h2{font-family:Georgia,serif;font-size:1.9rem;line-height:1.18;margin:4px 0 8px}
.listing-grid{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,1fr);gap:26px;align-items:start}
.empty-note{background:var(--soft);border-radius:12px;padding:20px;margin:22px 0}
/* article */
.article-wrap{max-width:820px}
.story{margin-top:8px}
.story h1{font-size:2.6rem}
.crumbs{color:var(--muted);margin:20px 0 14px;font-size:.9rem}
.crumbs a{text-decoration:none;font-weight:600}
.crumbs a:hover{color:var(--red)}
.byline-row{display:flex;gap:12px;align-items:center;border-top:1px solid var(--line);border-bottom:1px solid var(--line);padding:13px 0;margin:16px 0}
.byline-avatar{background:var(--navy);color:#fff;font-weight:800;border-radius:50%;width:44px;height:44px;display:flex;align-items:center;justify-content:center;flex:none}
.byline{margin:0;line-height:1.45}
.story-tools{display:flex;gap:9px;flex-wrap:wrap;margin:14px 0}
.story-tools button{min-height:44px;background:var(--card);color:var(--navy);border:1.5px solid var(--navy);border-radius:999px;padding:9px 18px;font-weight:700;cursor:pointer}
[data-theme=dark] .story-tools button{color:#fff;border-color:#47608f}
.story-tools button:hover{background:var(--navy);color:#fff}
.story figure img{aspect-ratio:16/9;object-fit:cover}
.story-body p{font-size:1.1rem;line-height:1.75;margin:0 0 18px}.story-body h2{font-size:1.35rem;margin:26px 0 10px}
.story-body>p:first-of-type::first-letter{font-family:Georgia,serif;font-size:3.1em;font-weight:800;float:left;line-height:.85;padding:4px 10px 0 0;color:var(--navy)}
[data-theme=dark] .story-body>p:first-of-type::first-letter{color:#fff}
.keypoints{background:var(--soft);border:1px solid var(--line);border-top:4px solid var(--red);border-radius:12px;padding:16px 20px;margin:20px 0}
.keypoints h2{font-family:Georgia,serif;margin:0 0 9px;font-size:1.2rem}
.keypoints ul{margin:0;padding-left:19px;line-height:1.65}
.why{background:var(--soft);border-left:4px solid var(--gold);border-radius:10px;padding:15px 19px;margin:20px 0}
.why h2{font-family:Georgia,serif;margin:0 0 7px;font-size:1.2rem}
.why p{margin:0;line-height:1.65}
.source{background:var(--soft);border:1px solid var(--line);padding:15px 18px;border-radius:10px;line-height:1.6}
.source a{color:var(--red);font-weight:700}
.tags{list-style:none;display:flex;gap:8px;flex-wrap:wrap;padding:0;margin:18px 0}
.tags a{border:1px solid var(--line);border-radius:999px;padding:8px 14px;text-decoration:none;display:inline-block;font-size:.9rem;font-weight:600}
.tags a:hover{border-color:var(--red);color:var(--red)}
.related-head{margin-top:34px}
.hashtags{color:var(--muted);font-weight:600;font-size:.92rem;margin:4px 0 18px}
.share-link{border:1px solid var(--line);border-radius:999px;padding:8px 14px;text-decoration:none;font-size:.9rem;font-weight:600;display:inline-block}
.share-link:hover{border-color:var(--red);color:var(--red)}
.foot-tags{list-style:none;padding:0;display:flex;flex-wrap:wrap;gap:6px}
.foot-tags a{border:1px solid rgba(255,255,255,.25);border-radius:999px;padding:4px 10px;font-size:.82rem;text-decoration:none;display:inline-block}
/* static / epaper */
.narrow{max-width:820px}
.narrow h1{margin-top:26px}
.narrow p{line-height:1.7}
.epaper h1{text-align:center;border-bottom:4px double var(--ink);padding-bottom:12px}
.ep-date{text-align:center;color:var(--muted);margin-top:22px;text-transform:uppercase;letter-spacing:.08em;font-size:.85rem}
.ep-grid{display:grid;grid-template-columns:1fr 1fr;gap:20px;margin-top:22px}
.ep-item{border-top:2px solid var(--ink);padding-top:9px}
.ep-item h3{font-family:Georgia,serif;line-height:1.3}
.epaper button{min-height:44px;background:var(--red);color:#fff;border:0;border-radius:8px;padding:10px 18px;font-weight:700;cursor:pointer}
/* footer */
.site-footer{background:var(--navy);color:#dbe4f5;margin-top:46px;padding:36px 0 18px}
.site-footer a{color:#fff;text-decoration:none}
.site-footer a:hover{text-decoration:underline}
.foot-grid{display:grid;grid-template-columns:2fr 1fr 1fr 2fr;gap:26px}
.foot-brand{font-family:Georgia,serif;font-size:1.55rem;color:#fff;font-weight:800;margin:0 0 9px}
.foot-brand em{color:#ff5c72;font-style:normal}
.site-footer h2{font-size:.82rem;text-transform:uppercase;letter-spacing:.12em;color:#93a7cc;margin:4px 0 13px}
.site-footer ul{list-style:none;padding:0;margin:0}
.site-footer li{margin:8px 0;font-size:.95rem}
#newsletter{display:flex;gap:8px;flex-wrap:wrap}
#newsletter input{min-height:44px;border-radius:8px;border:1px solid #47608f;padding:10px 13px;flex:1;min-width:170px;background:rgba(255,255,255,.06);color:#fff}
#newsletter input::placeholder{color:#93a7cc}
#newsletter button{min-height:44px;background:var(--red);color:#fff;border:0;border-radius:8px;padding:10px 18px;font-weight:700;cursor:pointer}
.foot-editions{display:flex;gap:18px;flex-wrap:wrap;border-top:1px solid #2a4470;margin-top:26px;padding-top:16px;font-size:.92rem}
.foot-editions span{color:#93a7cc;text-transform:uppercase;letter-spacing:.1em;font-size:.75rem;align-self:center}
.foot-base{border-top:1px solid #2a4470;margin-top:16px;padding-top:13px;font-size:.87rem;color:#aebedd}
.hub-strip{display:flex;gap:10px;flex-wrap:wrap;margin:22px 0 4px}
.hub-chip{border:1.5px solid var(--navy);border-radius:999px;padding:10px 16px;text-decoration:none;font-weight:700;color:var(--navy)}
[data-theme=dark] .hub-chip{color:#fff;border-color:#47608f}
.hub-chip span{color:var(--muted);font-weight:600;font-size:.85rem}
.hub-chip:hover{border-color:var(--red);color:var(--red)}
.guide-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:16px;margin:20px 0 34px}
.guide-card{border:1px solid var(--line);border-radius:12px;padding:16px;background:var(--card)}
.guide-card h2{font-size:1.08rem;margin:4px 0 8px}.guide-card p{color:var(--muted);margin:0}
.guide-more,.sitemap-latest{line-height:1.9;padding-left:18px}
.sitemap-list{columns:2;column-gap:34px;line-height:1.9;padding-left:18px}
@media(max-width:560px){.sitemap-list{columns:1}.guide-grid{grid-template-columns:1fr}}
.foot-social{margin:14px 0 0}.foot-social a{display:inline-flex;align-items:center;gap:8px;font-weight:700}
.more-links{display:flex;gap:9px;flex-wrap:wrap;margin:16px 0}
.more-links a{background:var(--soft);border:1px solid var(--line);border-radius:999px;padding:9px 15px;text-decoration:none;font-weight:700;font-size:.92rem}
.more-links a:hover{border-color:var(--red);color:var(--red)}
.story-faq{border-top:3px solid var(--navy);margin:24px 0;padding-top:14px}
.story-faq h2{font-family:Georgia,serif;font-size:1.35rem}
.story-faq h3{font-size:1.02rem;margin:16px 0 5px}
.story-faq p{color:var(--muted);line-height:1.65;margin:0}
/* responsive */
@media(max-width:1020px){
.hero-grid{grid-template-columns:minmax(0,3fr) minmax(0,2fr)}
.hero-grid .rail{grid-column:1/-1}
.grid{grid-template-columns:1fr 1fr}
.why-grid{grid-template-columns:1fr}
.listing-grid{grid-template-columns:1fr}
.masthead-in{grid-template-columns:1fr;text-align:center}
.masthead-left{display:none}
.masthead-right{align-items:center}
}
@media(max-width:720px){
.section-grid{grid-template-columns:1fr}
.latest-grid{grid-template-columns:1fr}
.listing-lead{grid-template-columns:1fr}
.explain{grid-template-columns:1fr}
.foot-grid{grid-template-columns:1fr 1fr}
.grid-2{grid-template-columns:1fr}
}
@media(max-width:560px){
.wrap{padding:0 14px}
.grid{grid-template-columns:1fr}
.ep-grid{grid-template-columns:1fr}
.foot-grid{grid-template-columns:1fr}
.hero-grid{grid-template-columns:1fr;gap:18px}
h1{font-size:1.95rem}
.lead h1{font-size:2rem}
.story h1{font-size:1.95rem}
.brand-name{font-size:1.9rem}
.brand-mark{padding:8px 10px}
.masthead{padding:16px 0 13px}
.search{width:100%}
.search input{flex:1;width:auto}
.masthead-right{width:100%}
.topbar-date{display:none}
.editions-label{display:none}
.countries{margin-left:0;flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none}.topbar-in{flex-wrap:nowrap;gap:8px}.topbar-live{font-size:.78rem}#theme-btn{flex:none}
.section-hero{padding:22px 20px}
.section-hero h1{font-size:1.85rem}
.listing-lead h2{font-size:1.5rem}
.why-band{padding:2px 18px 20px}
.small-card{grid-template-columns:84px 1fr}
.small-thumb img{width:84px;height:64px}
}
/* compact news density (owner order 2026-12-31): smaller text/spacing overall, responsive kept */
body{font-size:15px;line-height:1.5}
.wrap{padding:0 14px}
.topbar{font-size:.78rem}.topbar-in{min-height:34px;gap:10px}.topbar a{padding:6px 6px}
#theme-btn{min-height:32px;padding:3px 11px}
.masthead{padding:12px 0 10px}.brand-name{font-size:2.05rem}.brand-mark{padding:8px 10px;font-size:.95rem}
.tagline{font-size:.86rem;margin-top:4px}.masthead-note{font-size:.8rem}
.search input{min-height:38px;padding:7px 12px;font-size:.9rem}.search button{min-height:38px;padding:7px 14px}
.mainnav a{padding:9px 10px;font-size:.84rem;min-height:40px}
.ticker-track{padding:4px 0}.ticker-track a{font-size:.86rem}.ticker-label{padding:4px 10px;font-size:.7rem}
.hero-grid{gap:18px;margin-top:16px;padding-bottom:16px}
h1{font-size:2.05rem}.lead h1{font-size:2.1rem}.dek{font-size:1rem;line-height:1.45}
.kicker{font-size:.7rem;margin-bottom:4px}
.meta,.byline{font-size:.8rem;margin-top:5px}
.stack-title{font-size:1.02rem;padding-bottom:6px}
.small-card{grid-template-columns:82px 1fr;gap:10px;padding:10px 0}
.small-card h3{font-size:.95rem;line-height:1.25}
.rail{padding:13px;border-radius:11px}.rail-head h2{font-size:1.1rem;padding-bottom:7px}
.trends li{padding:7px 0;gap:10px}.trend-num{font-size:1.35rem;min-width:24px}
.section-head{margin:20px 0 12px;padding-bottom:6px}.section-head h2{font-size:1.35rem}
.card-body{padding:11px 13px 12px}.card h3{font-size:1.08rem;line-height:1.25}
.card-dek{font-size:.88rem;line-height:1.45}
.list-item{padding:9px 0}.list-item h3{font-size:1.02rem}
.why-band{padding:4px 18px 18px;margin-top:24px;border-radius:13px}
.explain{padding:17px;margin:24px 0 4px;border-radius:13px;gap:18px}.explain h2{font-size:1.22rem}
.section-hero{padding:20px 22px;margin-top:16px;border-radius:13px}.section-hero h1{font-size:1.9rem}
.listing-lead{gap:18px;margin:17px 0;padding-bottom:17px}.listing-lead h2{font-size:1.55rem}
.story h1{font-size:2.15rem}.crumbs{margin:14px 0 9px;font-size:.85rem}
.byline-row{padding:9px 0;margin:11px 0}.byline-avatar{width:37px;height:37px}
.story-tools{margin:10px 0;gap:7px}.story-tools button{min-height:38px;padding:7px 14px}
figure{margin:10px 0}figcaption{font-size:.78rem;margin-top:5px}
.story-body p{font-size:1rem;line-height:1.65;margin:0 0 13px}.story-body h2{font-size:1.2rem;margin:19px 0 7px}
.keypoints{padding:12px 16px;margin:15px 0}.keypoints h2{font-size:1.08rem}
.why{padding:11px 15px;margin:15px 0}.why h2{font-size:1.08rem}
.source{padding:11px 14px}.tags{margin:13px 0}.tags a{padding:6px 11px;font-size:.85rem}
.hashtags{font-size:.86rem;margin-bottom:13px}.share-link{padding:6px 11px;font-size:.85rem}
.story-faq{margin:17px 0;padding-top:10px}.story-faq h2{font-size:1.2rem}.story-faq h3{font-size:.97rem;margin:12px 0 4px}
.site-footer{margin-top:32px;padding:26px 0 14px}.foot-grid{gap:18px}
.foot-brand{font-size:1.32rem}.site-footer li{margin:6px 0;font-size:.9rem}
.foot-editions{margin-top:18px;padding-top:12px}.foot-base{margin-top:12px;padding-top:10px;font-size:.82rem}
.hub-strip{margin:15px 0 2px}.hub-chip{padding:8px 13px}
@media(max-width:560px){
.wrap{padding:0 12px}h1{font-size:1.62rem}.lead h1{font-size:1.68rem}.story h1{font-size:1.62rem}
.brand-name{font-size:1.6rem}.masthead{padding:11px 0 9px}
.hero-grid{gap:13px}.small-card{grid-template-columns:74px 1fr}
.section-hero{padding:16px 15px}.section-hero h1{font-size:1.5rem}
.listing-lead h2{font-size:1.3rem}.dek{font-size:.95rem}
}

/* professional polish 2026-12-31 */
.views{display:inline-flex;align-items:center;gap:4px;color:var(--muted);font-weight:600;white-space:nowrap}
.views .eye-ic{flex:none;opacity:.85}
.views-pill{margin-left:auto;border:1px solid var(--line);border-radius:999px;padding:5px 11px;font-size:.84rem;background:var(--surface,#fff);color:var(--ink)}
.card{transition:transform .18s ease,box-shadow .18s ease}
.card:hover{transform:translateY(-3px);box-shadow:0 10px 28px rgba(10,25,60,.14)}
.card-img{overflow:hidden}.card-img img{transition:transform .35s ease}.card:hover .card-img img{transform:scale(1.04)}
.small-card,.list-item{transition:background .15s ease;border-radius:10px}
.small-card:hover,.list-item:hover{background:rgba(127,127,127,.07)}
.section-head h2::after{content:"";display:block;width:44px;height:3px;background:var(--red);margin-top:5px;border-radius:2px}
.trend-num{text-shadow:0 1px 0 rgba(0,0,0,.06)}
.story-tools{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.story-tools button,.share-link{transition:border-color .15s ease,color .15s ease,background .15s ease}
.story-tools button:hover{border-color:var(--red);color:var(--red)}
a:focus-visible,button:focus-visible{outline:2px solid var(--red);outline-offset:2px}
.tags a{transition:border-color .15s ease,color .15s ease}
@media(max-width:560px){.views-pill{margin-left:0}.byline-row{flex-wrap:wrap}}
@media print{.topbar,.mainnav,.ticker,.ad,.site-footer,.story-tools,.masthead-right{display:none}}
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
if(sb)sb.addEventListener('click',function(){var data={title:sb.getAttribute('data-title')||document.title,text:(sb.getAttribute('data-title')||'')+' '+(sb.getAttribute('data-text')||''),url:location.href};
if(navigator.share)navigator.share(data);else if(navigator.clipboard)navigator.clipboard.writeText(data.text+' '+location.href).then(function(){sb.textContent='Link copied';});});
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

/* Real view counter (Abacus): article hits once per session; cards read only. */
function fmtViews(n){if(n>=1e6)return (n/1e6).toFixed(1).replace(/[.]0$/,'')+'M';if(n>=1e3)return (n/1e3).toFixed(1).replace(/[.]0$/,'')+'K';return String(n);}
function showViews(el,v){var n=el.querySelector('.views-n');if(n&&typeof v==='number'){n.textContent=fmtViews(v);el.hidden=false;}}
var hitEl=document.querySelector('[data-view-hit]');
if(hitEl){var hslug=hitEl.getAttribute('data-view-hit');var seen=false;
try{seen=sessionStorage.getItem('pw-viewed-'+hslug)==='1';}catch(e){}
fetch('https://abacus.jasoncameron.dev/'+(seen?'get':'hit')+'/pulswire-zobaerio/'+encodeURIComponent(hslug))
.then(function(r){return r.json();}).then(function(d){showViews(hitEl,d.value);
try{sessionStorage.setItem('pw-viewed-'+hslug,'1');}catch(e){}}).catch(function(){});}
var viewEls=Array.from(document.querySelectorAll('[data-view-slug]'));
if(viewEls.length){var queue=viewEls.slice(),active=0;
function pump(){while(active<4&&queue.length){(function(el){active++;
fetch('https://abacus.jasoncameron.dev/get/pulswire-zobaerio/'+encodeURIComponent(el.getAttribute('data-view-slug')))
.then(function(r){return r.json();}).then(function(d){showViews(el,d.value);})
.catch(function(){}).then(function(){active--;pump();});})(queue.shift());}}
if('IntersectionObserver' in window){var io=new IntersectionObserver(function(es){es.forEach(function(en){
if(en.isIntersecting){io.unobserve(en.target);queue.push(en.target);pump();}});},{rootMargin:'200px'});
queue=[];viewEls.forEach(function(el){io.observe(el);});}else{pump();}}
})();
"""

if __name__=="__main__":
    build()

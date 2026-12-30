#!/usr/bin/env python3
"""Pulswire hourly auto-news: Google Trends RSS + Google News RSS.

Runs in GitHub Actions every hour (no human approval needed).
- Reads Google Trends trending searches for US/CA/AU/JP/CN.
- For the strongest new trends + top headlines per country, adds a short
  original-word Pulswire brief with named source + link. Never copies
  article body text; RSS descriptions are used only as a one-line,
  attributed summary. Dedupes by slug/title, caps archive size.
"""
import json, os, re, html, sys, time, urllib.request, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import deepen
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data/articles.json")
UA = {"User-Agent": "Mozilla/5.0 (compatible; PulswireBot/1.0)"}
ET_TZ = timezone(timedelta(hours=-5))

GEOS = [("US", "USA"), ("CA", "Canada"), ("AU", "Australia"), ("JP", "Japan"), ("CN", "China")]
NEWS_FEEDS = [
    # (country, category, query, hl, gl, ceid)
    ("USA", "USA", "United States top news", "en-US", "US", "US:en"),
    ("USA", "Tech", "technology AI United States", "en-US", "US", "US:en"),
    ("USA", "Business", "US economy markets jobs", "en-US", "US", "US:en"),
    ("USA", "Sports", "NFL NBA sports United States", "en-US", "US", "US:en"),
    ("USA", "USA", "White House Congress Senate Trump United States politics", "en-US", "US", "US:en"),
    ("USA", "Weather", "United States weather storm snow forecast", "en-US", "US", "US:en"),
    ("USA", "Business", "US inflation jobs Federal Reserve housing gas prices", "en-US", "US", "US:en"),
    ("USA", "Entertainment", "Hollywood movies Netflix United States entertainment", "en-US", "US", "US:en"),
    ("Canada", "Canada", "Canada top news", "en-CA", "CA", "CA:en"),
    ("Australia", "Australia", "Australia top news", "en-AU", "AU", "AU:en"),
    ("Japan", "Japan", "Japan top news technology", "en-US", "JP", "JP:en"),
    ("China", "China", "China top news technology economy", "en-US", "CN", "CN:en"),
]
IMG = {"USA": "capitol.jpg", "Canada": "canada-cyber.jpg", "Australia": "tokyo.jpg",
       "Japan": "tokyo.jpg", "China": "connected-car.jpg", "Tech": "chip.jpg",
       "Business": "jobs.jpg", "Sports": "football.jpg", "Weather": "snow.jpg",
       "Entertainment": "worldcup.jpg", "Local": "delivery.jpg", "Top Stories": "capitol.jpg"}
CAP = {"capitol.jpg": "File photo: The U.S. Capitol in Washington, D.C.",
       "canada-cyber.jpg": "File photo: Toronto skyline with the CN Tower.",
       "tokyo.jpg": "File photo: Tokyo cityscape.",
       "connected-car.jpg": "Illustrative photo: A connected electric car.",
       "chip.jpg": "Illustrative photo: A computer chip.",
       "jobs.jpg": "File photo: People at work in an office.",
       "football.jpg": "File photo: An American football stadium.",
       "snow.jpg": "File photo: Snow falling in a city.",
       "worldcup.jpg": "File photo: A soccer stadium.",
       "delivery.jpg": "File photo: A delivery van on a city street."}
ALT = {k: v.replace("File photo: ", "").replace("Illustrative photo: ", "") for k, v in CAP.items()}

def slugify(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:90]

def clean(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", html.unescape(s)).strip()

def fetch(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read()

def parse_rss(raw):
    items = []
    try:
        root = ET.fromstring(raw)
    except Exception:
        return items
    for it in root.iter("item"):
        def t(tag):
            e = it.find(tag)
            return clean(e.text) if e is not None and e.text else ""
        src = it.find("source")
        items.append({
            "title": t("title"), "link": t("link"), "desc": t("description"),
            "pub": t("pubDate"),
            "source": clean(src.text) if src is not None and src.text else "",
            "traffic": t("{https://trends.google.com/trending/rss}approx_traffic"),
        })
    return items

def now_et():
    return datetime.now(ET_TZ).replace(microsecond=0).isoformat()

KNOWN_ENTITIES = ["Donald Trump","Trump","Joe Biden","Biden","Senate","Congress","Supreme Court",
 "White House","Federal Reserve","Anthropic","OpenAI","xAI","Grok","Nvidia","Apple","Google",
 "Microsoft","Amazon","Netflix","Meta","Tesla","Ford","Boeing","NFL","NBA","MLB","NHL","FIFA",
 "World Cup","Ukraine","Russia","South Korea","North Korea","Iran","Israel","Gaza","Epstein","TSMC","California","Texas","Florida","New York","SpaceX","ChatGPT","Gemini","TikTok","Bitcoin","FDA","CDC","ICE"]
TOPIC_WORDS = [("artificial intelligence","AI"),("deepfake","deepfakes"),("semiconductor","semiconductors"),
 ("chip","computer chips"),("recall","product recalls"),("snow","snow"),("storm","storms"),
 ("hurricane","hurricanes"),("wildfire","wildfires"),("flood","flooding"),("earthquake","earthquakes"),
 ("inflation","inflation"),("jobless","jobless claims"),("stock market","stock market"),
 ("election","elections"),("lawsuit","lawsuits"),("court","courts"),("tariff","tariffs"),
 ("climate","climate"),("football","football"),("soccer","soccer"),("cyber","cybersecurity"),
 ("housing","housing"),("mortgage","mortgages"),("gasoline","gas prices"),("crypto","cryptocurrency"),
 ("immigr","immigration"),("visa","visas"),("health","health"),("vaccine","vaccines"),
 ("school","education"),("police","police"),("shooting","shootings"),("wildfire","wildfires"),
 ("heat wave","heat waves"),("playoff","playoffs"),("movie","movies"),("netflix","streaming")]
def extract_tags(title, category, country):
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
    tags=[]
    for t in found[:5]:
        if t.lower() not in [x.lower() for x in tags]: tags.append(t)
    return tags[:6]
def classify(title, feed_category):
    """Strong topic signals override the feed bucket (country feeds would
    otherwise file a tech story under 'Canada')."""
    low=title.lower()
    rules=[("Weather",("snow","storm","hurricane","flood","wildfire","heat wave","cold snap","tornado")),
           ("Sports",("nfl","nba","mlb","nhl","touchdown","playoff","championship","world cup","olympic")),
           ("Tech",("artificial intelligence"," ai ","chip","semiconductor","software","app ","cyber","smartphone","robot")),
           ("Business",("stock","market","inflation","jobs report","economy","tariff","earnings","bank","mortgage","gas prices")),
           ("Entertainment",("movie","film","netflix","concert","album","box office","streaming"))]
    for cat,words in rules:
        if any(w in low for w in words): return cat
    return feed_category


# --- Unique trend-matched images (owner order 2026-12-29) ---
# The hourly workflow commits only data/articles.json, so images are stored
# as remote URLs. Source: Wikipedia page image verified on Wikimedia
# Commons (free licence only, credited). Never source-article photos.
WIKI_UA = {"User-Agent": "PulswireBot/1.0 (https://pulsewire-global-news.vercel.app; contact zobaerhasan431@gmail.com)"}
BAD_IMG_WORDS = ("logo", "map", "diagram", "icon", "screenshot", "seal", "coat_of_arms",
                 "flag_of", "signature", "chart", "poster", "cover_art", "album_cover")
CAT_TOPIC = {"USA": "United States Capitol Washington", "Tech": "computer technology",
             "Business": "stock market trading floor", "Sports": "American football stadium",
             "Weather": "snow storm city", "Entertainment": "movie theatre cinema",
             "Canada": "Toronto skyline", "Australia": "Sydney harbour",
             "Japan": "Tokyo skyline", "China": "Shanghai skyline", "Local": "city street"}

def _wiki_api(host, params):
    url = f"https://{host}/w/api.php?" + urllib.parse.urlencode(params)
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers=WIKI_UA)
            with urllib.request.urlopen(req, timeout=25) as r:
                d = json.load(r)
            if "error" in d:  # e.g. search too busy: brief retry
                time.sleep(2 + attempt * 3); continue
            return d
        except Exception:
            time.sleep(2 + attempt * 3)
    return {}

def _commons_verified(filenames, used):
    """Return scored free-licensed Commons images for filenames."""
    if not filenames: return []
    d = _wiki_api("commons.wikimedia.org", {
        "action": "query", "format": "json",
        "titles": "|".join("File:" + f for f in filenames[:8]),
        "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1200})
    out = []
    for pg in d.get("query", {}).get("pages", {}).values():
        ii = (pg.get("imageinfo") or [{}])[0]
        if not ii: continue
        em = ii.get("extmetadata", {})
        lic = (em.get("LicenseShortName", {}).get("value") or "").strip()
        if not lic or any(x in lic.lower() for x in ("fair", "non-free", "nonfree")): continue
        if ii.get("mime") not in ("image/jpeg", "image/png"): continue
        w, h = ii.get("width", 0), ii.get("height", 0)
        if w < 400 or h < 280: continue
        name = pg.get("title", "").lower().replace(" ", "_")
        if any(b in name for b in BAD_IMG_WORDS): continue
        url = (ii.get("thumburl") or ii.get("url", "")).split("?")[0]
        if not url.startswith("https://") or url in used: continue
        artist = clean(em.get("Artist", {}).get("value", ""))[:80] or "Wikimedia Commons contributor"
        score = (2 if w >= 1000 else 0) + (2 if w >= h else 0) + (1 if 1.2 <= w / max(h,1) <= 2.2 else 0)
        out.append((score, {"image": url, "credit_url": ii.get("descriptionurl", ""),
                            "caption": f"File photo via Wikimedia Commons: {artist}, {lic}. Illustrative image for this story.",
                            "alt": ""}))
    return [x[1] for x in sorted(out, key=lambda x: -x[0])]

def commons_image_for(query, used):
    """Unique Commons image matching query (trend/entity), or None."""
    qwords = {w for w in re.findall(r"[a-z0-9]+", query.lower()) if len(w) > 2}
    if not qwords: return None
    d = _wiki_api("en.wikipedia.org", {
        "action": "query", "format": "json", "generator": "search",
        "gsrsearch": query, "gsrlimit": 6, "prop": "pageimages",
        "piprop": "name", "pilimit": 6})
    names = []
    for pg in sorted(d.get("query", {}).get("pages", {}).values(),
                     key=lambda x: x.get("index", 99)):
        fn = pg.get("pageimage")
        if not fn: continue
        title_words = set(re.findall(r"[a-z0-9]+", pg.get("title", "").lower()))
        fn_words = set(re.findall(r"[a-z0-9]+", fn.lower()))
        # Strict relevance: multi-word subjects need 2+ matching words in
        # page title or filename; single generic words never match alone.
        generic = {"blue","the","new","top","best","live","news","star","king","rock","fire","gold"}
        need = 2 if len(qwords) >= 2 else 1
        if len(qwords) == 1 and (list(qwords)[0] in generic or len(list(qwords)[0]) < 4):
            return None
        if len(qwords & title_words) >= need or len(qwords & fn_words) >= need:
            names.append(fn)
    for img in _commons_verified(names, used):
        img["alt"] = f"{query.strip().title()} — file photo"
        return img
    return None

def find_unique_image(queries, used, category, country):
    for q in queries:
        if q and q.lower() not in ("google trends", "usa", "news"):
            try:
                img = commons_image_for(q, used)
            except Exception as e:
                print("image search failed", q, e); img = None
            if img: return img
    # Category fallback rotates subjects so fallbacks are not all one photo
    topics = {"USA": ["United States Capitol Washington", "New York City skyline",
                      "American flag Washington DC", "Chicago skyline", "Los Angeles skyline"],
              "Entertainment": ["movie theatre cinema", "Hollywood sign", "concert stage lights"],
              "Sports": ["American football stadium", "basketball arena", "baseball stadium"],
              "Business": ["stock market trading floor", "Wall Street New York", "office buildings city"],
              "Tech": ["computer technology", "smartphone close up", "data center servers"],
              "Weather": ["snow storm city", "thunderstorm clouds", "rain city street"]}
    opts = topics.get(category) or [CAT_TOPIC.get(category) or CAT_TOPIC.get(country, "")]
    start = abs(hash((queries[0] if queries else category) or category)) % len(opts)
    for k in range(len(opts)):
        try:
            img = commons_image_for(opts[(start + k) % len(opts)], used)
        except Exception:
            img = None
        if img: return img
    return None

def make_article(title, dek, category, country, source_name, source_url, tags, trend_term=None, used_images=None):
    img = IMG.get(category) or IMG.get(country, "capitol.jpg")
    title = title.split(" - ")[0].strip() if " - " in title else title
    # Google News RSS descriptions often just repeat "Title Source"; a dek
    # that duplicates the headline reads as a defect, so drop it and let
    # the honest fallback summary below stand in.
    if dek and (dek.lower().startswith(title.lower())
                or title.lower() in dek.lower() and len(dek) < len(title) + 40):
        dek = ""
    tags = extract_tags(title, category, country)
    topic = tags[0] if tags else category
    short_trend = trend_term if trend_term and len(trend_term.split()) <= 3 else None
    uniq = find_unique_image([short_trend, topic] + tags + [trend_term], used_images or set(), category, country)
    if not uniq and used_images and img in used_images:
        # never repeat the same local fallback photo in recent articles
        for cand in dict.fromkeys(IMG.values()):
            if cand not in used_images:
                img = cand; break
    if not dek:
        dek = (f"The latest on {topic}: {source_name} reporting on this {category.lower() if category!=country else 'developing'} story "
               f"from {country}, summarised by Pulswire with the original source linked for verification.")
    art = {
        "slug": slugify(title), "title": title,
        "dek": dek[:300],
        "category": category, "country": country, "tags": tags,
        "published": now_et(), "source_name": source_name, "source_url": source_url,
        "image": uniq["image"] if uniq else img,
        "alt": uniq["alt"] if uniq else ALT.get(img, "News photo"),
        "caption": uniq["caption"] if uniq else CAP.get(img, "File photo."),
        "credit_url": uniq["credit_url"] if uniq else "",
        "keywords": ", ".join(dict.fromkeys(tags + [country + " news", category + " news", "Pulswire"])),
        "key_points": [dek[:220],
                       f"Reported by {source_name} — the original reporting is linked at the end of this story.",
                       f"Filed under {category} · {country} news, updated hourly as the story develops."],
        "why": f"{topic} is in focus for readers in {country} right now. Pulswire links the "
               f"original reporting by {source_name} so every detail can be checked at the source.",
        "body": [
            dek,
            f"The report comes from {source_name}. Pulswire checks Google Trends every hour "
            f"for the United States, Canada, Australia, Japan and China, and publishes verified, "
            f"developing stories in original words with a link to the source.",
            "This is a developing story. Details may change as officials and reporters confirm more "
            "information; the linked source carries the latest verified reporting.",
        ],
    }
    deepen.deepen(art)
    return art

def main():
    data = json.load(open(DATA))
    # GitHub's scheduled workflows are frequently delayed or dropped, so
    # the workflow now attempts every 15 minutes; this guard keeps the
    # publishing cadence hourly (owner order 2026-12-26: 24 posts/day,
    # one Google-Trends-led post every hour) by skipping attempts that
    # land within 50 minutes of the last update (manual runs publish).
    if os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch":
        try:
            last = datetime.fromisoformat(data.get("updated", ""))
            age_min = (datetime.now(ET_TZ) - last).total_seconds() / 60
            if age_min < 50:
                print(f"skip: last update {age_min:.0f} min ago (<50)")
                return
        except Exception:
            pass
    existing = {a["slug"] for a in data["articles"]}
    def too_similar(title):
        words=set(re.findall(r"[a-z0-9]+", title.lower()))
        if len(words)<4: return False
        for a in added + data["articles"][:60]:
            other=set(re.findall(r"[a-z0-9]+", a["title"].lower()))
            if other and len(words & other)/max(len(words),len(other))>=0.8:
                return True
        return False
    titles = {a["title"].lower() for a in data["articles"]}
    added, trending = [], []
    used_images = {a.get('image','') for a in data['articles'][:80]}

    # 1) Google Trends boards
    for geo, country in GEOS:
        try:
            items = parse_rss(fetch(f"https://trends.google.com/trending/rss?geo={geo}"))
        except Exception as e:
            print("trends", geo, "failed", e); continue
        for it in items[:10]:
            if it["title"]:
                trending.append({"term": it["title"], "geo": country,
                                 "bucket": (it["traffic"] or "").replace(",", "") or "Trending"})
    def english(t):
        letters=[c for c in t if c.isalpha()]
        return bool(letters) and sum(c.isascii() for c in letters)/len(letters)>=0.9
    trending=[t for t in trending if english(t["term"])]
    if trending:
        trending.sort(key=lambda x: 0 if x["geo"] == "USA" else 1)
        seen=set(); dedup=[]
        for t in trending:
            if t["term"].lower() not in seen:
                seen.add(t["term"].lower()); dedup.append(t)
        data["trending"] = dedup[:10]
        trending = dedup

    # 2) Google News headlines per country/category (max 2 new per feed,
    # 12 total, USA-weighted). Two passes — one story per feed first, then a second —
    # so the USA/Canada feeds cannot fill the cap before Australia,
    # Japan and China are reached. Gambling/affiliate promo headlines
    # (promo codes, betting apps, prediction markets) are not news and
    # are filtered out; they reached the top story slot on 2026-12-18.
    bad = ("|", "via ", "Link to", "full story", "comments section", "Market Minute")
    bad_terms = ("promo code", "invite code", "bonus code", "betting",
                 "sportsbook", "prediction market", "casino", "odds boost",
                 "sign-up bonus", "signup bonus", "prediction, odds", "picks for", "betting odds", "parlay")
    feed_items = []
    for country, category, q, hl, gl, ceid in NEWS_FEEDS:
        url = ("https://news.google.com/rss/search?q=" + urllib.parse.quote(q + " when:1d")
               + f"&hl={hl}&gl={gl}&ceid={ceid}")
        try:
            feed_items.append((country, category, parse_rss(fetch(url))))
        except Exception as e:
            print("news", country, category, "failed", e)
    # Trend-driven (owner order 2026-12-31): THREE Google-Trends-led
    # articles per hourly run = 72 trend posts/day, each a DIFFERENT
    # trend term (USA first, then Canada/Australia/Japan English trends
    # if USA terms are exhausted). Each story's headline or summary must
    # actually mention its trend, so posts truly follow the trend
    # instead of merely being tagged with it. Quality guardrails stay:
    # gambling/promo/adult/deceptive filters, named source + link,
    # unique licensed image, no invented facts (AdSense review live).
    trend_order=[x for x in trending if x["geo"]=="USA"]+[x for x in trending if x["geo"]!="USA"]
    used_terms=set()
    for t in trend_order:
        if len(added) >= 3: break
        if t["term"].lower() in used_terms: continue
        try:
            q=urllib.parse.quote(t["term"] + " when:1d")
            items=parse_rss(fetch(f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"))
        except Exception as e:
            print("trend news failed", e); continue
        for it in items:
            title=it["title"].split(" - ")[0].strip()
            trend_words={w for w in re.findall(r"[a-z0-9]+", t["term"].lower()) if len(w)>2}
            hay=(title+" "+clean(it["desc"])).lower()
            if (not title or len(title)>115 or len(title)<25
                    or any(b in title.lower() for b in bad_terms)
                    or slugify(title) in existing or title.lower() in titles or too_similar(title)
                    or not trend_words or not any(w in hay for w in trend_words)):
                continue
            art=make_article(title, clean(it["desc"])[:280], classify(title,t["geo"]), t["geo"],
                             it["source"] or "Google News", it["link"], [],
                             trend_term=t["term"], used_images=used_images)
            used_images.add(art["image"])
            trend_tag=t["term"].strip().title()
            art["tags"]=([trend_tag,"Google Trends"]+[x for x in art["tags"] if x not in (trend_tag,"Google Trends")])[:6]
            art["keywords"]=", ".join(dict.fromkeys([t["term"].strip(),trend_tag,"Google Trends"]+art["tags"]+[art["country"]+" news",art["category"]+" news","Pulswire"]))
            added.append(art); existing.add(art["slug"]); titles.add(title.lower())
            used_terms.add(t["term"].lower())
            break
    feed_items.sort(key=lambda x: 0 if x[0]=="USA" else 1)
    for per_feed_cap in (1, 2):
        for country, category, items in feed_items:
            if len(added) >= 3:
                break
            n = sum(1 for a in added
                    if a["country"] == country and a["category"] == category)
            for it in items:
                if n >= per_feed_cap or len(added) >= 3:
                    break
                title = it["title"].split(" - ")[0].strip()
                if (not title or len(title) > 115 or len(title) < 25
                        or any(b in title for b in bad)
                        or any(b in title.lower() for b in bad_terms)
                        or slugify(title) in existing or title.lower() in titles or too_similar(title)):
                    continue
                source = it["source"] or "Google News"
                dek = clean(it["desc"])
                if len(dek) > 280:
                    dek = dek[:277].rsplit(" ", 1)[0] + "…"
                art = make_article(title, dek, classify(title, category), country, source, it["link"],
                                   [country, category, "breaking news"], used_images=used_images)
                used_images.add(art["image"])
                if art["slug"] in existing:
                    continue
                added.append(art); existing.add(art["slug"]); titles.add(title.lower()); n += 1

    # Multi-source clustering: name other outlets covering the same story.
    for art in added:
        words = set(re.findall(r"[a-z0-9]+", art["title"].lower())) - {
            "the","a","an","of","to","in","on","for","and","with","as","at","by","is","are"}
        extras = []
        for _c, _cat, items in feed_items:
            for it in items:
                other = set(re.findall(r"[a-z0-9]+", it["title"].lower()))
                if words and len(words & other) / max(len(words), 1) >= 0.45:
                    src = it["source"] or ""
                    if src and src != art["source_name"] and src not in extras:
                        extras.append(src)
        if extras:
            art.pop("deepened", None)
            art["body"] = []
            deepen.deepen(art, extras[:3])
    if added:
        data["articles"] = (added + data["articles"])[:600]
    deepened = sum(1 for a in data["articles"] if deepen.deepen(a))
    if deepened:
        print(f"deepened {deepened} existing articles")
    data["updated"] = now_et()
    json.dump(data, open(DATA, "w"), indent=2, ensure_ascii=False)
    if added:
        try:
            cfg=json.load(open(os.path.join(ROOT,"config.json")))
            key=cfg.get("indexnow_key","")
            if key:
                payload=json.dumps({"host":"pulsewire-global-news.vercel.app","key":key,
                    "keyLocation":f"https://pulsewire-global-news.vercel.app/{key}.txt",
                    "urlList":[f"https://pulsewire-global-news.vercel.app/news/{a['slug']}/" for a in added]+["https://pulsewire-global-news.vercel.app/"]}).encode()
                req=urllib.request.Request("https://api.indexnow.org/indexnow",data=payload,headers={"Content-Type":"application/json"})
                urllib.request.urlopen(req,timeout=15)
                print("indexnow pinged", len(added))
        except Exception as e:
            print("indexnow failed", e)
    print(f"added={len(added)} trending={len(data.get('trending', []))} total={len(data['articles'])}")

if __name__ == "__main__":
    main()

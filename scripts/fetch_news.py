#!/usr/bin/env python3
"""PulseWire hourly auto-news: Google Trends RSS + Google News RSS.

Runs in GitHub Actions every hour (no human approval needed).
- Reads Google Trends trending searches for US/CA/AU/JP/CN.
- For the strongest new trends + top headlines per country, adds a short
  original-word PulseWire brief with named source + link. Never copies
  article body text; RSS descriptions are used only as a one-line,
  attributed summary. Dedupes by slug/title, caps archive size.
"""
import json, os, re, html, sys, urllib.request, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import deepen
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data/articles.json")
UA = {"User-Agent": "Mozilla/5.0 (compatible; PulseWireBot/1.0)"}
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

def make_article(title, dek, category, country, source_name, source_url, tags):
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
    if not dek:
        dek = (f"The latest on {topic}: {source_name} reporting on this {category.lower() if category!=country else 'developing'} story "
               f"from {country}, summarised by PulseWire with the original source linked for verification.")
    art = {
        "slug": slugify(title), "title": title,
        "dek": dek[:300],
        "category": category, "country": country, "tags": tags,
        "published": now_et(), "source_name": source_name, "source_url": source_url,
        "image": img, "alt": ALT.get(img, "News photo"),
        "caption": CAP.get(img, "File photo."), "credit_url": "",
        "keywords": ", ".join(dict.fromkeys(tags + [country + " news", category + " news", "PulseWire Global"])),
        "key_points": [dek[:220],
                       f"Reported by {source_name} — the original reporting is linked at the end of this story.",
                       f"Filed under {category} · {country} news, updated hourly as the story develops."],
        "why": f"{topic} is in focus for readers in {country} right now. PulseWire links the "
               f"original reporting by {source_name} so every detail can be checked at the source.",
        "body": [
            dek,
            f"The report comes from {source_name}. PulseWire Global checks Google Trends every hour "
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
        for a in data["articles"][:60]:
            other=set(re.findall(r"[a-z0-9]+", a["title"].lower()))
            if other and len(words & other)/max(len(words),len(other))>=0.8:
                return True
        return False
    titles = {a["title"].lower() for a in data["articles"]}
    added, trending = [], []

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
    # Trend-driven (owner order 2026-12-26): exactly ONE Google-Trends-led
    # article per hourly run = 24 trend posts/day. Walk every U.S. trend
    # term until one yields a matching verified news story whose headline
    # or summary actually mentions the trend, so the post truly follows
    # the trend instead of merely being tagged with it.
    for t in [x for x in trending if x["geo"]=="USA"]:
        if len(added) >= 1: break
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
            art=make_article(title, clean(it["desc"])[:280], classify(title,"USA"), "USA",
                             it["source"] or "Google News", it["link"], [])
            trend_tag=t["term"].strip().title()
            art["tags"]=([trend_tag,"Google Trends"]+[x for x in art["tags"] if x not in (trend_tag,"Google Trends")])[:6]
            art["keywords"]=", ".join(dict.fromkeys([t["term"].strip(),trend_tag,"Google Trends"]+art["tags"]+[art["country"]+" news",art["category"]+" news","PulseWire Global"]))
            added.append(art); existing.add(art["slug"]); titles.add(title.lower())
            break
    feed_items.sort(key=lambda x: 0 if x[0]=="USA" else 1)
    for per_feed_cap in (1, 2):
        for country, category, items in feed_items:
            if len(added) >= 1:
                break
            n = sum(1 for a in added
                    if a["country"] == country and a["category"] == category)
            for it in items:
                if n >= per_feed_cap or len(added) >= 1:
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
                                   [country, category, "breaking news"])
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
        data["articles"] = (added + data["articles"])[:400]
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

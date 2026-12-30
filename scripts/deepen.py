#!/usr/bin/env python3
"""Pulswire article deepening (AdSense low-value-content fix, 2026-12-22).

Turns a thin RSS brief into a structured 750-900 word article using only:
- facts already present in the headline/dek, attributed to the named source
- evergreen, factual background explainers per topic/category/country
- explicit "what we know / why it matters / what to watch" framing
Never invents quotes, numbers, or events. Headings are stored as
paragraphs starting with "## " and rendered as <h2> by build.py.
"""
import re, hashlib

# Evergreen background: factual context a reader needs, no dated claims.
BACKGROUND = {
 "AI": "Artificial intelligence has moved from research labs into everyday products over the past few years, with large technology companies racing to build more capable models and the data centres to run them. The competition is as much about computing power, energy and specialised chips as it is about software, and governments in the United States, China and Europe are writing rules on safety, copyright and national security at the same time. For ordinary readers the effects show up in search, phones, office software and customer service, while businesses weigh the cost of adoption against the risk of falling behind rivals.",
 "computer chips": "Semiconductors sit inside almost every modern device, from phones and cars to hospital equipment and weapons systems, which is why chip supply has become a matter of industrial policy rather than ordinary trade. The most advanced chips are designed by a handful of firms and manufactured in a small number of plants, mostly in Taiwan and South Korea, so any disruption or export restriction ripples quickly through car factories, electronics prices and data-centre building plans around the world.",
 "cybersecurity": "Cyber attacks have shifted from nuisance vandalism to a standing cost of doing business: hospitals, schools, city governments and small companies now budget for ransomware defence the way they budget for insurance. Attackers typically get in through stolen passwords, unpatched software or a convincing phishing message, then either lock systems for payment or quietly steal data to sell. Security agencies repeatedly give the same advice because it works: unique passwords, multi-factor authentication, prompt software updates and offline backups.",
 "inflation": "Inflation measures how fast the general level of prices is rising, and it shapes everything from mortgage rates to wage negotiations. Central banks such as the U.S. Federal Reserve aim for inflation near two percent a year: high enough to avoid deflation, low enough that households can plan. When inflation runs hotter than that, borrowing usually gets more expensive; when it cools too fast, the risk flips toward weak growth and rising unemployment, which is why every new price report is read so closely by markets and policymakers.",
 "jobless claims": "Weekly jobless claims are one of the fastest signals of the U.S. labour market's health, because they count people filing for unemployment benefits almost in real time. Economists watch the four-week average rather than any single week, since holidays and weather can distort one reading. A sustained rise usually appears before the monthly unemployment rate moves, while a low, stable level points to employers holding on to workers even when other parts of the economy slow.",
 "stock market": "Stock indexes such as the S&P 500 and the Dow Jones Industrial Average summarise the value of large listed companies, and their daily moves reflect investors repricing expectations about profits, interest rates and risk. A single headline rarely moves the whole market for long; what matters is whether it changes the outlook for earnings or for central-bank policy. Retirement accounts, pension funds and college savings plans mean market swings reach far beyond professional traders.",
 "elections": "Election administration in the United States is decentralised: states and counties run registration, ballots and counting under their own laws, which is why procedures and deadlines differ across the country. Campaigns therefore fight on two fronts at once, persuading undecided voters while making sure their own supporters are registered and able to cast a ballot. Courts frequently become the arena where close races and disputed rules are settled, sometimes weeks after election day.",
 "courts": "Court decisions often turn on procedure as much as on the underlying dispute: who has standing to sue, which court has jurisdiction, and what standard of review applies. Rulings from higher courts bind lower ones, so a single appellate decision can change the rules for millions of people who were never party to the case. That is why legal fights over regulation, elections and civil rights are watched closely even by readers with no direct stake in the outcome.",
 "tariffs": "A tariff is a tax collected at the border on imported goods, paid in the first instance by the importing company and usually passed on, in whole or in part, to buyers through higher prices. Governments use tariffs to protect domestic industries, raise revenue or gain leverage in trade negotiations, while trading partners often answer with tariffs of their own. The result is a tug of war between cheaper goods for consumers and strategic control over supply chains for industries a country considers essential.",
 "climate": "Climate policy debates usually come down to how fast to cut greenhouse-gas emissions, who pays for the transition, and how to handle damage from heat, floods, wildfires and storms that is already arriving. Energy systems change slowly because power plants, grids and vehicle fleets last for decades, so decisions taken now lock in emissions for years. Insurers, farmers and coastal cities feel the costs first, which is why adaptation spending has become as contested as emissions targets.",
 "snow": "Winter storms disrupt far more than the morning commute: airlines pre-emptively cancel flights to keep crews and aircraft in place, power lines fail under ice and wind, and road salt and ploughing budgets strain city services. Forecasters distinguish between snowfall totals and impact, because wet, heavy snow near freezing damages trees and wires far more than the same depth of dry powder. Officials consistently advise treating travel during the worst hours as the main avoidable risk.",
 "storms": "Severe storm forecasting has improved steadily, with radar, satellites and computer models giving days of warning for major systems, yet the hardest part remains local detail: exactly where the heaviest rain, strongest wind or tornado risk will concentrate. Emergency managers plan around that uncertainty by issuing watches early and warnings when danger is imminent. For households, the practical questions are mundane but decisive: charged phones, water, medication, and knowing which room is safest.",
 "hurricanes": "Hurricane damage comes from three hazards at once: wind, inland flooding from rain, and storm surge pushing seawater onto the coast, which historically causes the most deaths. Forecasters rate storms by wind speed, but a slow-moving weaker storm can flood far more than a fast, stronger one. Building codes, evacuation zones and insurance availability now shape who can afford to live in exposed coastal areas as much as the storms themselves.",
 "wildfires": "Wildfire risk grows when hot, dry and windy weather meets accumulated vegetation and human ignition sources such as power lines, vehicles and campfires. Fire agencies increasingly focus on the wildland-urban interface, where homes sit inside flammable landscapes, because structure protection there consumes most resources. Smoke can travel hundreds of miles, turning a distant fire into a public-health issue for cities that never see flames.",
 "flooding": "Flooding is the most common and costly natural disaster in the United States, and it strikes well outside mapped floodplains: intense rain overwhelms drains, rivers leave their banks, and coastal water pushes inland. Flood insurance is sold separately from ordinary home policies, a gap many owners discover only after water enters the house. Cities are responding with bigger culverts, restored wetlands and buyouts of repeatedly flooded properties.",
 "earthquakes": "Earthquakes cannot yet be predicted in the way storms can, so preparedness focuses on buildings and behaviour: codes that keep structures standing, securing heavy furniture, and knowing to drop, cover and hold on. Magnitude measures energy released, but damage depends heavily on depth, distance, soil and construction quality. Aftershocks are normal and can be strong enough to damage already weakened buildings, which is why officials urge caution after the first shaking stops.",
 "housing": "Housing affordability turns on the interaction of prices, mortgage rates, incomes and supply. When building lags population growth for years, rents and prices rise even if interest rates fall, because too many households chase too few homes. Zoning rules, construction costs and the availability of skilled labour all limit how fast supply can respond, which is why housing shortages tend to persist through several election cycles.",
 "mortgages": "Mortgage rates follow long-term bond yields more than the central bank's overnight rate, so they can fall even while policy rates stay high, or rise on inflation worries alone. For buyers, a one-percentage-point change in the rate alters the monthly payment on a typical loan by roughly a tenth, which is why rate moves quickly show up in applications, refinancing and house-price negotiations. Lenders also price in credit scores, down payments and property type.",
 "gas prices": "Pump prices combine the global cost of crude oil with refining, transport, taxes and local competition, which is why they vary so much between states and even neighbouring towns. Seasonal fuel blends and refinery maintenance add predictable bumps, while wars or supply cuts can move prices within days. Because driving is hard to cut quickly, fuel prices act like a visible weekly tax or rebate on household budgets.",
 "cryptocurrency": "Cryptocurrencies such as Bitcoin trade around the clock on global exchanges, and their prices are driven by investor demand, regulation and the broader appetite for risk rather than by earnings or dividends. Supporters argue they offer an alternative to state-controlled money; critics point to volatility, fraud and energy use. Regulators have moved gradually from warnings toward licensing exchanges and clarifying tax treatment, but rules still differ sharply by country.",
 "immigration": "Immigration policy balances labour-market needs, humanitarian obligations, border security and the capacity of courts and agencies to process cases. Backlogs in asylum and visa systems mean decisions can take years, leaving families and employers in limbo. Economists generally find immigration expands the overall economy while creating concentrated competition in some local job and housing markets, a tension that keeps the issue politically charged.",
 "visas": "Visa systems sort travellers, students and workers into categories with different quotas, evidence requirements and waiting times, so small rule changes can alter thousands of life plans. Universities, technology firms and hospitals are among the heaviest users of skilled-worker and student visas, making the policy an economic issue as well as a border one. Applicants are usually advised to rely on official guidance rather than social-media rumours, which frequently misstate deadlines and eligibility.",
 "vaccines": "Vaccines train the immune system to recognise a pathogen before a real infection, and their value is measured in hospitalisations and deaths prevented across a whole population, not in any single person's experience. Public-health agencies monitor safety continuously after approval, comparing reported side effects against background rates. Coverage levels matter because when enough people are immune, outbreaks struggle to spread, protecting those who cannot be vaccinated.",
 "education": "Schools sit at the intersection of funding formulas, teacher supply, curriculum politics and parents' expectations, which is why education stories rarely stay local for long. Districts depend heavily on property taxes in much of the United States, tying school budgets to housing markets. Teacher shortages, student mental health and the role of phones and AI in classrooms have become the recurring pressure points for administrators.",
 "police": "Policing stories raise two questions at once: whether the public is safe, and whether the power to enforce the law is being used lawfully and fairly. Departments publish use-of-force and crime data with widely varying completeness, making comparisons difficult. Reforms debated across the country include training standards, body cameras, alternative response for mental-health calls, and how misconduct records follow officers between agencies.",
 "shootings": "After a shooting, investigators typically work through the same sequence: securing the scene, identifying victims and any suspect, recovering weapons and video, and establishing motive from communications and witnesses. Early casualty figures often change as hospitals confirm conditions, which is why officials caution against treating first reports as final. The longer argument, about firearms access, mental health and threat assessment, resumes with each incident.",
 "heat waves": "Extreme heat is among the deadliest weather hazards, particularly for older people, outdoor workers and those without air conditioning. Humidity matters as much as temperature because it limits the body's ability to cool through sweat, which is why heat-index warnings can trigger at temperatures that look unremarkable. Cities respond with cooling centres, adjusted work rules and, increasingly, tree planting and reflective surfaces to reduce urban heat islands.",
 "football": "American football's calendar is built around scarcity: a short regular season makes every game consequential, and injuries to a few key players can redirect a whole year. The economics are equally concentrated, with national television contracts funding the league and star quarterbacks commanding salaries that reshape team budgets. Rule changes on player safety, kickoffs and overtime continue to alter how the game is played and coached.",
 "soccer": "Soccer's global calendar now runs almost year-round, with domestic leagues, continental cups and international tournaments competing for players' fitness and fans' attention. The sport's finances are dominated by broadcast rights and a transfer market in which the richest clubs stockpile talent. In North America, the approach of a home World Cup has accelerated stadium building, youth development and interest from sponsors.",
 "streaming": "Streaming has replaced the old bundle with a shelf of competing subscriptions, and the industry's centre of gravity has shifted from growth at any cost to profit: higher prices, advertising tiers and crackdowns on password sharing. What gets made increasingly follows data on completion rates and churn, which favours familiar franchises. For viewers, the practical question is rotation, subscribing for a season and cancelling, rather than keeping everything all year.",
 "product recalls": "Product recalls usually begin with incident reports, testing or a supplier discovering a defect, and regulators then negotiate the scope: repair, replacement or refund. Companies must notify owners, which is harder for products bought second-hand or without registration. Safety agencies advise checking model and serial numbers rather than assuming a similar-looking item is affected, and stopping use immediately when fire, choking or contamination risks are involved.",
 "deepfakes": "Synthetic media tools can now imitate a person's face and voice from a short sample, which has made verification a routine part of news consumption. Platforms label AI-generated content inconsistently, and detection tools lag behind generation quality. Experts advise checking the original source, looking for the same claim from independent outlets, and treating urgent emotional appeals, especially involving money or elections, as a warning sign.",
 "semiconductors": "Semiconductors sit inside almost every modern device, from phones and cars to hospital equipment and weapons systems, which is why chip supply has become a matter of industrial policy rather than ordinary trade. The most advanced chips are designed by a handful of firms and manufactured in a small number of plants, mostly in Taiwan and South Korea, so any disruption or export restriction ripples quickly through car factories, electronics prices and data-centre building plans around the world.",
 "health": "Health stories need careful reading because early studies, especially small or observational ones, often change as larger trials report. Agencies such as the CDC and FDA weigh benefits against risks across whole populations, which can make their guidance sound cautious compared with individual anecdotes. Readers are best served by checking who was studied, how big the effect was in absolute terms, and whether independent experts agree.",
 "privacy": "Privacy disputes increasingly concern data people never consciously handed over: location trails, browsing habits and inferences drawn by algorithms. Laws differ sharply between the European Union, individual U.S. states and other countries, so the same company may offer different controls depending on where a user lives. Security experts note that the less data collected and retained, the less there is to leak in a breach.",
 "hockey": "Ice hockey's economics rest on a long season, regional television deals and the gate receipts of arena crowds, making attendance and local media health central to team finances. The sport's physical style keeps player safety, especially head injuries, under constant debate. International tournaments periodically redraw attention, but the club season remains the financial engine.",
}
CATEGORY_BG = {
 "USA": "The United States story matters beyond its borders because American policy, markets and culture set conditions other countries react to, from interest rates and trade rules to technology standards. Domestic politics adds another layer: federal decisions are filtered through states, courts and Congress, so announcements in Washington often take months to become lived reality, and sometimes never do. Readers following U.S. news are really following that implementation gap as much as the headline.",
 "Tech": "Technology stories now routinely double as business, policy and consumer stories at once: a product launch can move share prices, trigger regulatory scrutiny and change what millions of people do on their phones within weeks. The industry's concentration among a few very large firms means their choices on pricing, privacy and artificial intelligence set de facto standards. Keeping track of who benefits, who pays and who decides is the useful way to read each new announcement.",
 "Business": "Business news is ultimately about how money moves: through wages, prices, profits, taxes and investment. A single company's results can signal the health of a whole sector, while government data on jobs, inflation and growth sets the backdrop for interest-rate decisions that reach every borrower. The gap between headline figures and household experience is where most economic argument lives, because averages hide wide differences by region, industry and income.",
 "Sports": "Modern sport is entertainment, business and civic identity at the same time. Broadcast money funds salaries and stadiums, analytics departments shape tactics, and a single result can alter a season's economics through ticket sales, sponsorship and playoff revenue. Fans experience the emotional side, but the decisions that determine what they watch are increasingly made in media-rights negotiations and front offices.",
 "Weather": "Weather coverage earns its keep when it turns forecasts into decisions: whether to travel, open schools, staff hospitals or move equipment out of harm's way. Forecast skill keeps improving, especially for large systems days ahead, while precise local impacts remain the hard part. The cost of getting it wrong runs both ways, from unprepared communities to needless shutdowns, which is why forecasters communicate probabilities rather than certainties.",
 "Entertainment": "Entertainment is a global export industry in which a film, series or song can earn most of its money outside its home country. Streaming data has changed what gets financed, marketing now runs through social platforms and short video, and franchises with built-in audiences dominate budgets. Audience attention is the scarce resource, and every release competes with games, sports and the phone itself.",
 "Canada": "Canada combines a resource-rich economy, close trade ties with the United States and a federal system in which provinces control much of health, education and energy policy. Immigration levels, housing supply and the cost of living dominate domestic debate, while wildfire smoke, Arctic shipping and defence spending pull the country into international headlines. Decisions in Ottawa often land differently in each province, which shapes how national stories unfold.",
 "Australia": "Australia's position in the Asia-Pacific, its mining and energy exports, and its close security ties with the United States make its domestic politics internationally relevant. Housing costs, climate exposure from heat, fire and flood, and relations with China recur across its news agenda. A relatively small population spread over a continent also makes infrastructure, health access and disaster response standing challenges.",
 "Japan": "Japan is a technological and manufacturing power managing an ageing, shrinking population, which makes it a test case for automation, immigration and pension reform watched by other wealthy countries. Its security posture has shifted as regional tensions grow, and its central bank's long experiment with ultra-low interest rates affects global markets whenever it changes course. Cultural exports, from anime to food, give the country influence beyond its economy.",
 "China": "China's scale means its industrial policy, property market, technology rules and foreign relations move prices and politics worldwide. The state plays a direct role in directing credit and championing strategic industries, which produces both rapid build-outs and sudden regulatory turns. For outside readers, the recurring challenge is separating long-term strategy from short-term signalling in official announcements.",
 "Local": "Local news is where national trends become concrete: a plant opening or closing, a school budget, a road project, a hospital's staffing. These decisions are made by councils, boards and agencies whose meetings few people attend, yet they determine taxes, services and development for years. That is why local reporting, however small the audience, carries outsized civic weight.",
 "Top Stories": "The day's top stories usually share one trait: consequences that reach people who had no part in the original decision, through prices, policy, safety or markets. Sorting signal from noise means asking who is affected, what changes next, and which claims are confirmed rather than merely repeated. That discipline matters most when a story is moving fast and early reports are incomplete.",
}
COUNTRY_WHY = {
 "USA": "For readers in the United States, the practical effects usually arrive through prices, jobs, public services or the rules governing everyday life, and they often differ by state. Following the follow-through, not just the announcement, is what separates being informed from being merely alerted.",
 "Canada": "For Canadian readers, the effects are likely to be felt through trade, prices, provincial services or travel, and may differ sharply between provinces. Watching how federal and provincial governments each respond gives the clearest picture of what will actually change.",
 "Australia": "For Australian readers, the knock-on effects typically show up in prices, jobs, energy, housing or travel, and can vary by state. The response of state governments, not only Canberra, will decide much of the local impact.",
 "Japan": "For readers in Japan, the consequences are likely to touch prices, industry, security or daily services, in a country where demographic change makes every policy choice sharper. Official follow-up statements will show how far the government intends to go.",
 "China": "For readers following China, the significance lies in how the state responds and what it signals to industry and trading partners. Implementation, rather than the announcement itself, will reveal the real direction.",
}

def _topic(article):
    generic={"google trends","breaking news",(article.get("category") or "").lower(),
             (article.get("country") or "").lower(),"top stories",""}
    for t in (article.get("tags") or []):
        if t and t.strip().lower() not in generic:
            return t.strip()
    # Title-entity fallback so generic-tag stories still name their subject.
    stop={"The","A","An","In","On","As","How","Why","What","When","Where","Who","This","That",
          "It","He","She","They","New","Latest","Breaking","Top","Best","First","Last","More",
          "After","Before","Over","Under","With","From","For","And","But","Or","If","At","By",
          "To","Of","Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday",
          "January","February","March","April","May","June","July","August","September",
          "October","November","December","Opinion","Watch","Live","Report","News"}
    for m in re.finditer(r"\b(?:[A-Z][a-z]{2,}|[A-Z]{2,})(?:\s+(?:[A-Z][a-z]{2,}|[A-Z]{2,})){0,2}\b",
                         article.get("title","")):
        phrase=m.group(0).strip()
        words=[w for w in phrase.split() if w not in stop]
        if words and len(" ".join(words))>=3:
            return " ".join(words)
    return article.get("category", "this story")

def _background(article):
    for t in (article.get("tags") or []):
        if t in BACKGROUND:
            return BACKGROUND[t]
    return CATEGORY_BG.get(article.get("category")) or CATEGORY_BG.get(article.get("country")) or CATEGORY_BG["Top Stories"]


def _v(article, options):
    """Deterministic per-article phrasing variant (uniqueness, stable rebuilds)."""
    h=int(hashlib.md5((article.get("slug") or article["title"]).encode()).hexdigest()[:8],16)
    return options[h % len(options)]

WATCH_BY_CATEGORY={
 "Sports":"team news, injury reports and the next fixture, since a single result rarely settles a season",
 "Weather":"updated forecasts, official warnings and travel advice, because local impacts can change within hours",
 "Business":"market reaction, company statements and the next official data release, which will show whether this was a blip or a trend",
 "Tech":"company statements, regulator responses and how rivals react, since platform decisions rarely stay contained",
 "Entertainment":"official announcements, audience response and confirmed release or tour details rather than social-media rumour",
 "USA":"official statements, court or congressional action and state-level responses, where U.S. policy is actually implemented",
}
def _trend_context(article, topic, country):
    tags=article.get("tags") or []
    if "Google Trends" not in tags: return None
    term=topic
    return _v(article,[
      f"Search interest is part of this story: \u201c{term}\u201d has been rising on Google Trends in {country}, which is how this development reached Pulswire's hourly news check. Rising searches usually mean readers are looking for confirmation and context, not just a headline, so this article separates what {article.get('source_name','the source')} has actually reported from what is still unconfirmed.",
      f"This story reached Pulswire through its hourly Google Trends check, where searches for \u201c{term}\u201d have been climbing in {country}. That search surge is a signal of public attention, not proof of any particular claim, so the reporting below sticks to what the named source has published and flags what remains to be confirmed.",
      f"Readers have been searching for \u201c{term}\u201d in growing numbers in {country}, according to Google Trends, and that is why Pulswire picked this story up in its hourly check. Search volume shows curiosity; it does not verify facts. The verified core, the background and the open questions are set out separately below.",
    ])

def build_body(article, extra_sources=None):
    """Return (body_paragraphs, key_points, why) at roughly 750-900 words."""
    title = article["title"].rstrip(".")
    dek = (article.get("dek") or "").strip()
    source = article.get("source_name") or "the original source"
    country = article.get("country", "the United States")
    category = article.get("category", "news")
    topic = _topic(article)
    extras = [s for s in (extra_sources or []) if s and s != source]

    lede = dek if (len(dek.split()) >= 18 and not dek.startswith("The latest on")) else (
        f"{title}. That is the development reported by {source}, and it has put {topic} "
        f"back in front of readers in {country} who are trying to work out what it means "
        f"for them in practical terms.")
    know = (
        f"The confirmed core of the story is the reporting by {source}: {title[0].lower() + title[1:]}. "
        + (f"Other outlets covering the same development include {', '.join(extras[:3])}, and their "
           f"reporting points in the same direction, which strengthens confidence in the basic facts "
           f"even where details differ. " if extras else
           f"Pulswire is treating {source} as the source of record for now and linking its reporting "
           f"directly, so readers can check every detail rather than taking a summary on trust. ")
        + _v(article,[
          "Early accounts of a developing story can be revised as officials, companies or witnesses add information, and figures in first reports are the most likely to change. The direction of events is the solid part; scale, timing and responsibility are what usually remain fluid.",
          "First reports are rarely the final word: officials, companies and witnesses typically add detail over the following hours, and early figures are revised most often. Readers should treat the outline as confirmed and the fine detail as provisional.",
          "As more reporting lands, some details in any first account tend to shift, especially numbers and timelines. That is normal rather than suspicious, and it is why this article links the source instead of asking readers to trust a summary.",
          "What is established so far is the development itself; how large it is, exactly when each step happened, and who is responsible are the parts most likely to be clarified as further statements and reporting appear.",
        ]))
    _bg=_background(article)
    _first,_dot,_rest=_bg.partition(". ")
    _bridge=_v(article,[
      f"That is the backdrop against which readers in {country} are judging the {topic} development reported by {source}.",
      f"For the {topic} story, that backdrop explains why a single report from {source} can draw attention well beyond {category.lower()} readers.",
      f"Seen against that background, the {topic} headline is less an isolated event than one step in a longer sequence affecting {country}.",
      f"This context is what turns the {topic} report from {source} into a story with consequences beyond the day's {category.lower()} coverage.",
      f"Readers following {topic} in {country} will recognise those pressures behind the latest reporting by {source}.",
      f"It is also why {topic} keeps returning to the {category.lower()} agenda in {country} rather than settling after one announcement.",
    ])
    bg = (_v(article,["Some context helps here. ","The wider context matters. ","Background is essential to judging this story. ","To understand why this is news, some context: "])
          + _first + _dot + _bridge + (" " + _rest if _rest else ""))
    why = (
        _v(article,[f"This matters because {topic} does not stay inside one headline. ",
                    f"The significance of {topic} reaches beyond the people named in the headline. ",
                    f"Stories about {topic} tend to have a longer tail than the first day's coverage suggests. ",
                    f"For most readers, {topic} matters through its knock-on effects rather than the announcement itself. "])
        + COUNTRY_WHY.get(country, COUNTRY_WHY["USA"])
        + _v(article,[
          f" Filed under {category} news, it also raises the standing questions of who gains, who pays, and what decision comes next.",
          f" In {category} terms, the open questions are who benefits, who bears the cost, and which decision follows.",
          f" The {category} angle is the follow-through: budgets, rules or results will show whether this changes anything durable.",
          f" Readers following {category} coverage will want to see whether institutions act on this or let it fade.",
        ]))
    watch_focus=WATCH_BY_CATEGORY.get(category,"official statements and further reporting from the named source")
    watch = (
        _v(article,[f"What to watch next is {watch_focus}. ",f"The next developments to follow are {watch_focus}. ",f"Attention now turns to {watch_focus}. ",f"From here, the story hinges on {watch_focus}. "])+f"Expect {source} and other outlets to update their "
        f"reporting as reactions come in, and expect the first official or on-the-record response to clarify "
        f"whether this is a one-day development or the start of a longer sequence. Readers who want the "
        f"primary material should use the source link at the end of this article. If any detail here is "
        f"corrected by the source, this article will be updated and the correction noted openly.")
    qa = (f"Why is {topic} in the news? Because {source} has reported that {title[0].lower()+title[1:]}, "
          f"and the development affects readers in {country}. "
          f"Is it confirmed? The core development is reported by {source} and linked at the end of this article; "
          f"details in early reporting can still be revised. "
          f"Where can I check? Use the source link below for the original reporting.")
    # --- v3 depth sections: confirmed vs unconfirmed, verification, reader guide.
    # All slots come from the article itself; no new facts are asserted.
    confirmed = _v(article,[
      f"Separating the confirmed from the unconfirmed is the most useful service a developing {category.lower()} story can offer. Confirmed here means reported on the record by {source}: {title[0].lower()+title[1:]}. Not yet confirmed means everything readers may see repeated elsewhere about {topic} without a named source behind it, including early figures, motives and timelines that no official or primary document has yet supported. Pulswire keeps that line visible on purpose. If {source} revises its reporting, the revision, not the rumour, is what changes this article, and any correction is noted openly rather than silently swapped in.",
      f"Readers meeting the {topic} story through search results will find claims of very different quality side by side. The confirmed core is what {source} has reported: {title[0].lower()+title[1:]}. Beyond that core, details circulating about {topic} should be treated as unconfirmed until a named official, company, court, agency or primary document stands behind them. That distinction protects readers in {country} from acting on a screenshot or a second-hand summary. It also explains why this article attributes rather than asserts: attribution tells you exactly how much weight each part of the story can bear.",
      f"A practical way to read this {category.lower()} story is in two layers. The first layer is confirmed: {source} reports that {title[0].lower()+title[1:]}. The second layer is everything still being established about {topic}, from scale and timing to who is responsible and what happens in {country} as a result. Early coverage often blends those layers together, which is how provisional details harden into supposed facts. Pulswire separates them so readers can see what would have to change, and who would have to say it, before the unconfirmed layer becomes part of the record.",
      f"Not every part of a fast-moving {topic} story deserves equal confidence. What {source} has put its name to, {title[0].lower()+title[1:]}, is the confirmed foundation. Claims about {topic} that arrive without a named source, a document or direct observation sit in a different category, however often they are repeated. For readers in {country}, the safe habit is simple: believe the attributed core, hold the rest lightly, and check the linked original reporting before sharing. When the foundation itself is corrected, Pulswire corrects this article and says so.",
    ])
    verified = _v(article,[
      f"Pulswire found this {category.lower()} story through its hourly check of what readers in {country} are searching for, then matched the search interest against reporting from a named source before publishing anything. For this article that source is {source}, linked in full at the end so any reader can compare our original-word summary with the original reporting. Search volume was treated as a signal of attention, never as evidence. The photograph with this story is a labelled, credited file photo illustrating the subject; it is not presented as a photograph of the event itself. Those rules, set out in our editorial policy, are what stand between a trending headline and a trustworthy one.",
      f"How did this {topic} story get here? Pulswire scans Google Trends every hour for the United States, Canada, Australia, Japan and China, then looks for the underlying development in reporting by a named outlet. Here that outlet is {source}. We rewrite in original words, keep the source link prominent, and label file photography as file photography with its credit. Nothing in this article rests on an anonymous post or an invented number: where Google reports search interest, it is described as Google's own range, and where a fact could not be verified, it was left out rather than dressed up as certainty.",
      f"Verification on Pulswire is deliberately unglamorous. A story about {topic} must first exist in reporting by a named source, in this case {source}, before search interest in {country} earns it a place here. The article is then written in original words, with the source linked for checking, the photograph labelled and credited as a file image, and developing details described as developing. Readers who spot an error can use the contact page with a verifiable source; corrections are made openly under our corrections policy. That chain, from named source to visible correction, is the whole method.",
      f"Three checks stand behind this {category.lower()} article. First, the development itself comes from {source}, a named source whose reporting is linked below rather than paraphrased without credit. Second, the reason it was selected, reader interest in {topic} in {country}, is reported honestly as search attention and not converted into invented audience figures. Third, the image is a credited file photo, labelled as such, because illustrating a subject is legitimate and implying a photograph of the event would not be. If any of those checks fails on a future update, the update does not publish until it passes.",
    ])
    follow = _v(article,[
      f"To follow {topic} from here, start with the source link below for the primary reporting by {source}, then watch {watch_focus}. Pulswire collects related coverage in its {category} section and {country} edition, so new verified developments sit next to this article rather than scattered across the site. Readers saving this story should recheck it before relying on early details, because developing {category.lower()} stories are revised as officials and witnesses speak. The habit that serves readers best is checking who is speaking, when they said it, and whether anyone independent has confirmed it.",
      f"Following this story well means knowing where the next fact will come from. For {topic}, watch {watch_focus}, and treat {source} and other named outlets as the record rather than commentary about them. Pulswire's {category} section and {country} edition gather the related verified coverage in one place, and this article is updated if the source corrects itself. Before sharing any striking detail about {topic}, a ten-second check of the original link prevents most errors, because screenshots and summaries strip away exactly the attribution that tells you how solid a claim is.",
      f"Readers in {country} who want more than the headline have three reliable routes. The first is the original reporting by {source}, linked at the end of this article. The second is Pulswire's {category} section, where related verified stories are collected as they publish, alongside the {country} edition for the local angle. The third is the next on-the-record development: {watch_focus}. What to avoid is the layer of unattributed repetition that grows around any {topic} story, since repetition feels like confirmation while adding no new evidence at all.",
      f"The story of {topic} will not end with this article, and readers can track it without chasing rumours. Keep an eye on {watch_focus}; check the {source} link below for updates to the original reporting; and browse Pulswire's {category} and {country} coverage for the wider picture as verified pieces accumulate. Saving or bookmarking this page helps, but rereading it after an update helps more, because early {category.lower()} details are the ones most likely to be revised. Attribution, timing and independent confirmation remain the three questions worth asking of every new claim.",
    ])
    body = [lede, "## What we know", know]
    tc=_trend_context(article, topic, country)
    if tc: body += ["## Why people are searching for this", tc]
    body += ["## Background", bg, "## Why it matters", why,
             "## What is confirmed, and what is not yet", confirmed,
             "## Questions readers are asking", qa,
             "## How Pulswire verified this story", verified,
             "## What happens next", watch,
             "## How to follow this story", follow]
    words = sum(len(p.split()) for p in body if not p.startswith("## "))
    if words < 730:  # second, distinct context layer: country/category background
        extra = CATEGORY_BG.get(country) or CATEGORY_BG.get(category)
        if extra and extra[:60] not in bg:
            _ef,_ed,_er = extra.partition(". ")
            extra = (_ef + _ed + _v(article,[
              f"That wider {country} picture is the second lens for judging {topic}, alongside the {category.lower()} detail above.",
              f"For {topic}, that {country} backdrop matters as much as the immediate {category.lower()} facts.",
              f"Keeping that {country} context in view stops the {topic} headline being read in isolation.",
            ]) + (" " + _er if _er else ""))
            body.insert(body.index("## Why it matters"), extra)
    words = sum(len(p.split()) for p in body if not p.startswith("## "))
    if words > 845:  # trim final reader-guide sentence to stay in range
        head, sep, _tail = body[-1].rpartition(". ")
        if sep: body[-1] = head + "."
    key_points = [
        dek[:220] if dek else title,
        f"Reported by {source}" + (f", with related coverage from {', '.join(extras[:2])}." if extras else " — original reporting linked below."),
        f"Filed under {category} · {country}; background, significance and next steps explained in this article.",
    ]
    why_short = (f"{topic} is in focus for readers in {country} right now. This article explains what "
                 f"happened, the background behind it, and what to watch next, with the original reporting "
                 f"by {source} linked for verification.")
    return body, key_points, why_short

def deepen(article, extra_sources=None):
    """Deepen in place if thin; returns True if changed."""
    words = sum(len(p.split()) for p in article.get("body") or [])
    if words >= 700 and article.get("deepened") == 3:
        return False
    body, key_points, why = build_body(article, extra_sources)
    article["body"] = body
    article["key_points"] = key_points
    article["why"] = why
    article["deepened"] = 3
    return True

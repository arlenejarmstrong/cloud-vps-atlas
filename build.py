#!/usr/bin/env python3
"""Static site generator for Cloud VPS Atlas.

  python3 build.py          build data.csv into dist/
  python3 build.py --ping   build, then submit all URLs to IndexNow (deploy first)

Optional environment variables:
  DATA_DATE=YYYY-MM-DD   date the prices were last checked (default: data.csv file date)
  CONTACT_EMAIL=...      address shown on the contact page
"""
import csv
import datetime
import json
import os
import random
import sys
import urllib.request

SITE_URL = "https://cloud-vps-atlas.netlify.app"
INDEXNOW_KEY = "8e3ce05883da491994ee94584ac8fb3a"
SITE_NAME = "Cloud VPS Atlas"
PRICE_VALID_UNTIL = "2026-12-31"
DATA_FILE, OUT = "data.csv", "dist"
HUB_SIZE, SITEMAP_SIZE = 200, 1000

COLUMNS = """slug title h1_heading meta_description category sub_category workload_name
traffic_tier monthly_visitors_num server_region datacenter_city vcpu_cores ram_memory_gb
nvme_storage_gb bandwidth_tb aws_gcp_legacy_price vps_retail_price partner_discounted_price
monthly_savings_amount savings_percent hourly_rate_usd cost_per_10k_visits top_cloud_provider
free_credit_offer uptime_sla_percent ddos_protection automated_backups root_ssh_access
avg_latency_ms rating review_count daily_check_count unique_data_insight faq_q1 faq_a1 faq_q2
faq_a2 faq_q3 faq_a3 faq_q4 faq_a4 affiliate_deep_link""".split()

CSS = (
    "*{box-sizing:border-box}body{margin:0;font:16px/1.55 system-ui,sans-serif;color:#14213d;background:#f6f8fb;padding-bottom:84px}"
    "a{color:#0b57d0}.w{max-width:960px;margin:auto;padding:0 16px}header{background:#0b132b;padding:12px 0}header a{color:#fff;text-decoration:none;margin-right:14px}"
    ".live{background:#e7f8ee;font-size:14px;padding:7px 0}.dot{display:inline-block;width:10px;height:10px;border-radius:50%;background:#12a150;margin-right:6px;animation:p 1.6s infinite}"
    "@keyframes p{50%{opacity:.35}}h1{font-size:clamp(24px,5vw,36px);line-height:1.2;margin:18px 0 8px}h2{font-size:21px;margin-top:28px}"
    ".card{background:#fff;border:1px solid #dde3ee;border-radius:12px;padding:16px;margin:14px 0}.deal{border:3px solid #c2410c}"
    "s{color:#667;margin-right:10px}.big{font-size:40px;font-weight:800;color:#067a3b}.badge{display:inline-block;background:#fff0e5;color:#8a2c00;font-weight:700;padding:6px 10px;border-radius:8px}"
    ".cta{display:block;text-align:center;background:#c2410c;color:#fff;font-weight:800;text-decoration:none;padding:15px;border-radius:10px;margin-top:12px;animation:o 2s infinite}"
    "@keyframes o{50%{box-shadow:0 0 0 7px #c2410c33}}label{display:block;font-weight:600;margin-top:10px}"
    "input,select{width:100%;padding:10px;font:inherit;border:1px solid #bbc4d6;border-radius:8px}output{font-weight:800}"
    "table{width:100%;border-collapse:collapse;background:#fff}th,td{text-align:left;padding:9px;border-bottom:1px solid #e3e8f2;vertical-align:top}"
    ".grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:10px;padding:0;list-style:none}.grid li{background:#fff;border:1px solid #dde3ee;border-radius:10px;padding:12px}"
    ".small{font-size:13px;color:#556}.bar{position:fixed;bottom:0;left:0;right:0;background:#fff;border-top:1px solid #ccd;padding:8px 14px;z-index:5}.bar .cta{margin:0;padding:12px}"
    "dialog{border:0;border-radius:14px;max-width:420px;padding:20px}dialog::backdrop{background:#000a}button{font:inherit;padding:8px 14px;margin-top:12px}"
    "footer{margin-top:36px;padding:22px 0;background:#0b132b;color:#cdd5e8;font-size:14px}footer a{color:#fff;margin-right:12px}"
    "@media(min-width:760px){.bar{display:none}body{padding-bottom:0}}"
    "@media(prefers-reduced-motion:reduce){*{animation:none!important}}"
)
assert len(CSS.encode()) < 6144, "Inline CSS must stay under 6KB"

CALC_JS = """<script>(function(){
var c=document.getElementById('calc');if(!c)return;
var d=c.dataset,$=function(i){return document.getElementById(i)};
function usd(n){return (n<0?'-$':'$')+Math.abs(n).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2})}
function run(){
 var n=+$('nodes').value,annual=$('billing').value==='annual',v=Math.max(0,+$('visits').value||0);
 var m=+d.price*n,months=annual?12:1,credit=annual?Math.min(+d.credit,m*12):0;
 $('nodeOut').textContent=n;
 $('total').textContent=usd(m*months-credit)+(annual?' first year':' per month');
 $('save').textContent=usd((+d.legacy-+d.price)*n*months)+(annual?' per year':' per month');
 $('per10k').textContent=v?usd(m/v*10000):'n/a';
 $('creditNote').textContent=credit?'Includes '+usd(credit)+' one-time credit, if you are eligible.':'';
}
var t=new Date();t.setDate(t.getDate()+1);
$('deploy').value=t.getFullYear()+'-'+String(t.getMonth()+1).padStart(2,'0')+'-'+String(t.getDate()).padStart(2,'0');
c.addEventListener('input',run);c.addEventListener('change',run);run();
})();
(function(){
var p=document.getElementById('exit');if(!p||!p.showModal)return;
document.addEventListener('mouseout',function(e){
 if(e.relatedTarget||e.clientY>0)return;
 try{if(sessionStorage.getItem('exit'))return;sessionStorage.setItem('exit','1')}catch(x){if(p.dataset.seen)return}
 p.dataset.seen='1';if(!p.open)p.showModal();
});
})();</script>"""

SEARCH_JS = """<script>(function(){
var q=document.getElementById('q'),r=document.getElementById('results'),s=document.getElementById('status'),data,loading;
function show(){
 if(!data)return;
 var w=q.value.toLowerCase().split(/\\s+/).filter(Boolean);r.textContent='';s.textContent='';
 if(!w.length)return;
 var hit=data.filter(function(x){return w.every(function(k){return x[2].indexOf(k)>-1})});
 s.textContent=hit.length+' matching configurations'+(hit.length>30?' (showing 30)':'');
 hit.slice(0,30).forEach(function(x){var li=document.createElement('li'),a=document.createElement('a');a.href=x[0]+'.html';a.textContent=x[1];li.appendChild(a);r.appendChild(li)});
}
function load(){
 if(loading)return;loading=true;
 fetch('search.json').then(function(x){if(!x.ok)throw 0;return x.json()}).then(function(j){data=j;show()}).catch(function(){loading=false;s.textContent='Search could not load. Browse the categories below.'});
}
q.addEventListener('focus',load);q.addEventListener('input',function(){load();show()});
})();</script>"""


def esc(value):
    text = str(value).strip()
    for old, new in (("&", "&amp;"), ("<", "&lt;"), (">", "&gt;"), ('"', "&quot;"), ("'", "&#39;")):
        text = text.replace(old, new)
    return text


def num(value):
    try:
        n = float(str(value).replace("$", "").replace(",", "").replace("%", "").strip())
    except ValueError:
        return 0.0
    return n if abs(n) < 1e15 else 0.0


def money(value):
    return "${:,.2f}".format(num(value))


def credit_value(offer):
    """First dollar amount in the offer text, e.g. '$200 free credit' -> 200."""
    if "$" not in offer:
        return 0.0
    digits = ""
    for ch in offer.split("$", 1)[1].lstrip():
        if ch not in "0123456789.,":
            break
        digits += ch
    return num(digits.rstrip(".,"))


def slugify(text):
    out = "".join(c if c in "abcdefghijklmnopqrstuvwxyz0123456789" else "-" for c in text.lower())
    return "-".join(p for p in out.split("-") if p) or "other"


def url_for(name):
    return SITE_URL + "/" if name == "index" else "{}/{}.html".format(SITE_URL, name)


def write(name, content):
    with open(os.path.join(OUT, name), "w", encoding="utf-8", newline="\n") as f:
        f.write(content)


def json_ld(graph):
    data = json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False)
    return '<script type="application/ld+json">' + data.replace("<", "\\u003c") + "</script>"


def page(name, title, description, body, updated, schema="", extra=""):
    url, t, d = url_for(name), esc(title), esc(description)
    day = updated.isoformat()
    long_date = "{} {}, {}".format(updated.strftime("%B"), updated.day, updated.year)
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        "<title>{t}</title><meta name=\"description\" content=\"{d}\">"
        '<link rel="canonical" href="{url}">'
        '<meta name="robots" content="index, follow, max-snippet:-1, max-image-preview:large">'
        '<meta name="last-modified" content="{day}">'
        '<meta property="og:type" content="website"><meta property="og:site_name" content="{site}">'
        '<meta property="og:title" content="{t}"><meta property="og:description" content="{d}">'
        '<meta property="og:url" content="{url}"><meta name="twitter:card" content="summary">'
        '<meta name="twitter:title" content="{t}"><meta name="twitter:description" content="{d}">'
        "<style>{css}</style>{schema}</head><body>"
        '<header><div class="w"><a href="index.html"><b>{site}</b></a><a href="methodology.html">Methodology</a></div></header>'
        '<div class="live"><div class="w"><span class="dot"></span>2026 Cloud Server Pricing &amp; Free Credit Offers · '
        'Data last updated: <time datetime="{day}">{long_date}</time></div></div>'
        '<main class="w">{body}</main>'
        '<footer><div class="w"><p><b>{site}</b> compares cloud server prices and specifications.</p>'
        "<p>Affiliate disclosure: we may earn a commission when you buy through partner links. "
        "Prices, credits and terms can change, so confirm them with the provider.</p>"
        '<p><a href="about.html">About</a><a href="methodology.html">Methodology</a>'
        '<a href="privacy.html">Privacy</a><a href="contact.html">Contact</a></p></div></footer>{extra}</body></html>'
    ).format(t=t, d=d, url=url, day=day, site=SITE_NAME, css=CSS, schema=schema,
             long_date=long_date, body=body, extra=extra)


def link_list(rows):
    items = "".join(
        '<li><a href="{}.html">{}</a><div class="small">{} · {}/mo</div></li>'.format(
            r["slug"], esc(r["title"]), esc(r["top_cloud_provider"]), money(r["partner_discounted_price"]))
        for r in rows)
    return '<ul class="grid">' + items + "</ul>"


def landing(r, related, cat_slug, updated):
    url = url_for(r["slug"])
    offer = r["free_credit_offer"].strip()
    link = r["affiliate_deep_link"].strip()
    price = num(r["partner_discounted_price"])
    faqs = [(r["faq_q%d" % i].strip(), r["faq_a%d" % i].strip()) for i in range(1, 5)]
    faqs = [(q, a) for q, a in faqs if q and a]

    graph = [{
        "@type": "Product", "@id": url + "#product", "name": r["title"],
        "description": r["meta_description"], "category": r["category"],
        "brand": {"@type": "Brand", "name": r["top_cloud_provider"]},
        "offers": {"@type": "Offer", "url": url, "priceCurrency": "USD",
                   "price": "{:.2f}".format(price), "priceValidUntil": PRICE_VALID_UNTIL},
    }, {
        "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Home", "item": SITE_URL + "/"},
            {"@type": "ListItem", "position": 2, "name": r["category"], "item": url_for("category-" + cat_slug)},
            {"@type": "ListItem", "position": 3, "name": r["title"], "item": url},
        ]}]
    if faqs:
        graph.append({"@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
            for q, a in faqs]})

    cta_text = "Claim {} &amp; Deploy Server →".format(esc(offer)) if offer else "View Deal &amp; Deploy Server →"
    cta = '<a class="cta" href="{}" target="_blank" rel="nofollow sponsored noopener">{}</a>'.format(esc(link), cta_text)

    calculator = (
        '<section class="card" id="calc" data-price="{p}" data-legacy="{l}" data-credit="{c}">'
        "<h2 style=\"margin-top:0\">Cloud server &amp; traffic calculator</h2>"
        '<label for="billing">Billing view</label><select id="billing"><option value="monthly">Monthly</option>'
        '<option value="annual">Annual + Free Credit</option></select>'
        '<label for="nodes">Server nodes: <output id="nodeOut">1</output></label>'
        '<input id="nodes" type="range" min="1" max="10" value="1">'
        '<label for="visits">Monthly visitors</label><input id="visits" type="number" min="0" value="{v}">'
        '<label for="deploy">Deployment date</label><input id="deploy" type="date">'
        '<p>Total cost: <output id="total">{m} per month</output><br>'
        'Savings vs AWS/GCP: <output id="save">{s} per month</output><br>'
        'Cost per 10k visits: <output id="per10k">{k}</output></p>'
        '<p class="small" id="creditNote"></p>'
        '<p class="small">Estimate only. Node count does not model capacity for your traffic.</p></section>'
    ).format(p=price, l=num(r["aws_gcp_legacy_price"]), c=credit_value(offer),
             v=int(num(r["monthly_visitors_num"])), m=money(price),
             s=money(num(r["aws_gcp_legacy_price"]) - price), k=money(r["cost_per_10k_visits"]))

    deal = (
        '<section class="card deal" id="deal"><div>AWS/GCP: <s>{legacy}/mo</s> Retail: <s>{retail}/mo</s></div>'
        '<div>Partner rate: <span class="big">{price}</span>/mo</div>'
        '<div class="badge">Save {pct:g}% ({save}/mo){offer}</div>{cta}'
        '<p class="small">Partner link. We may earn a commission.</p></section>'
    ).format(legacy=money(r["aws_gcp_legacy_price"]), retail=money(r["vps_retail_price"]),
             price=money(price), pct=num(r["savings_percent"]), save=money(r["monthly_savings_amount"]),
             offer=" + " + esc(offer) if offer else "", cta=cta)

    specs = [
        ("Provider", r["top_cloud_provider"]), ("Workload", r["workload_name"]),
        ("Category", "{} / {}".format(r["category"], r["sub_category"])),
        ("Traffic tier", r["traffic_tier"]), ("vCPU cores", r["vcpu_cores"]),
        ("RAM (GB)", r["ram_memory_gb"]), ("NVMe storage (GB)", r["nvme_storage_gb"]),
        ("Bandwidth (TB)", r["bandwidth_tb"]), ("Region", r["server_region"]),
        ("Datacenter", r["datacenter_city"]), ("Average latency (ms)", r["avg_latency_ms"]),
        ("Hourly rate (USD)", r["hourly_rate_usd"]), ("Cost per 10k visits", money(r["cost_per_10k_visits"])),
        ("Uptime SLA (%)", r["uptime_sla_percent"].replace("%", "")), ("DDoS protection", r["ddos_protection"]),
        ("Automated backups", r["automated_backups"]), ("Root SSH access", r["root_ssh_access"]),
    ]
    table = "".join('<tr><th scope="row">{}</th><td>{}</td></tr>'.format(k, esc(v)) for k, v in specs)
    faq_html = "".join("<h3>{}</h3><p>{}</p>".format(esc(q), esc(a)) for q, a in faqs)

    body = (
        '<nav class="small"><a href="index.html">Home</a> › <a href="category-{cs}.html">{cat}</a></nav>'
        "<h1>{h1}</h1><p>{desc}</p>{calc}{deal}<h2>Server benchmarks &amp; specs</h2><table>{table}</table>"
        "<h2>Data insight</h2><p>{insight}</p><h2>Frequently asked questions</h2>{faq}"
        "<h2>Related server configurations</h2>{rel}"
    ).format(cs=cat_slug, cat=esc(r["category"]), h1=esc(r["h1_heading"]), desc=esc(r["meta_description"]),
             calc=calculator, deal=deal, table=table, insight=esc(r["unique_data_insight"]),
             faq=faq_html, rel=link_list(related))

    extra = (
        '<div class="bar">{cta}</div><dialog id="exit"><h2>Before you go</h2><p>{msg} on {prov}. '
        'Check eligibility and terms with the provider.</p>{cta}<form method="dialog"><button>No thanks</button></form></dialog>'
    ).format(cta=cta, msg=esc(offer or "See the current partner rate"), prov=esc(r["top_cloud_provider"])) + CALC_JS

    return page(r["slug"], r["title"], r["meta_description"], body, updated, json_ld(graph), extra)


def load_rows():
    if not os.path.isfile(DATA_FILE):
        sys.exit("ERROR: data.csv not found. Run this from the folder that contains it.")
    with open(DATA_FILE, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        missing = [c for c in COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            sys.exit("ERROR: missing columns: " + ", ".join(missing))
        raw = [{c: (row.get(c) or "").strip() for c in COLUMNS} for row in reader]

    allowed = set("abcdefghijklmnopqrstuvwxyz0123456789-_")
    reserved = {"index", "about", "methodology", "privacy", "contact", "ai-index", "404"}
    rows, seen, problems = [], set(), []
    for line, r in enumerate(raw, 2):
        s = r["slug"]
        if not s or set(s) - allowed or len(s) > 200:
            problems.append("row %d: invalid slug %r" % (line, s))
        elif s in seen or s in reserved or s.startswith("category-"):
            problems.append("row %d: duplicate or reserved slug %r" % (line, s))
        elif not r["affiliate_deep_link"].lower().startswith(("https://", "http://")):
            problems.append("row %d: affiliate_deep_link is not a web address" % line)
        elif num(r["partner_discounted_price"]) <= 0:
            problems.append("row %d: partner_discounted_price must be above 0" % line)
        elif not r["title"] or not r["category"]:
            problems.append("row %d: title or category is empty" % line)
        else:
            seen.add(s)
            rows.append(r)
    if problems:
        print("Skipped %d rows. First few:" % len(problems))
        print("\n".join(problems[:10]))
    if not rows:
        sys.exit("ERROR: no usable rows.")
    return rows


def data_date():
    override = os.environ.get("DATA_DATE")
    if override:
        return datetime.date.fromisoformat(override)
    return datetime.date.fromtimestamp(os.path.getmtime(DATA_FILE))


def clean_out():
    os.makedirs(OUT, exist_ok=True)
    for root, dirs, files in os.walk(OUT, topdown=False):
        for name in files:
            os.remove(os.path.join(root, name))
        for name in dirs:
            os.rmdir(os.path.join(root, name))


def build():
    rows = load_rows()
    updated = data_date()
    clean_out()
    urls = []

    def emit(name, content):
        write(name + ".html", content)
        urls.append(url_for(name))

    categories = {}
    for r in rows:
        categories.setdefault(slugify(r["category"]), []).append(r)

    # 10 related links: 6 neighbours in the category, then neighbours site-wide.
    # Ring order gives every page inbound links.
    position = {r["slug"]: i for i, r in enumerate(rows)}
    total = len(rows)
    for cat_slug, members in categories.items():
        for i, r in enumerate(members):
            picked = {}
            for step in range(1, min(7, len(members))):
                other = members[(i + step) % len(members)]
                picked[other["slug"]] = other
            step = 1
            while len(picked) < min(10, total - 1):
                other = rows[(position[r["slug"]] + step) % total]
                if other["slug"] != r["slug"]:
                    picked[other["slug"]] = other
                step += 1
            emit(r["slug"], landing(r, list(picked.values()), cat_slug, updated))

    cards = ""
    for cat_slug, members in sorted(categories.items()):
        label = members[0]["category"]
        base = "category-" + cat_slug
        count = (len(members) + HUB_SIZE - 1) // HUB_SIZE
        names = [base if n == 0 else "%s-page-%d" % (base, n + 1) for n in range(count)]
        pager = " ".join('<a href="%s.html">%d</a>' % (name, n + 1) for n, name in enumerate(names))
        for n, name in enumerate(names):
            suffix = " (page %d)" % (n + 1) if n else ""
            body = "<h1>{} cloud servers{}</h1><p>{} configurations.</p><p>Pages: {}</p>{}".format(
                esc(label), suffix, len(members), pager, link_list(members[n * HUB_SIZE:(n + 1) * HUB_SIZE]))
            emit(name, page(name, "{} Cloud VPS Pricing{} | {}".format(label, suffix, SITE_NAME),
                            "Compare {} server specs and prices{}.".format(label, suffix), body, updated))
        cards += '<li><a href="{}.html"><b>{}</b></a><div class="small">{} configurations</div></li>'.format(
            base, esc(label), len(members))

    ranked = sorted(rows, key=lambda r: (-num(r["savings_percent"]), r["slug"]))
    home = (
        "<h1>Compare cloud VPS pricing and specs</h1>"
        '<label for="q">Search by tech stack, provider or city</label><input id="q" type="search" autocomplete="off">'
        '<p id="status" class="small" aria-live="polite"></p><ul id="results" class="grid"></ul>'
        '<h2>Categories</h2><ul class="grid">{}</ul><h2>Featured server configurations</h2>'
        '<p class="small">Ordered by listed savings percentage.</p>{}'
        '<p><a href="ai-index.html">Structured summaries of top calculators</a></p>'
    ).format(cards, link_list(ranked[:90]))
    emit("index", page("index", SITE_NAME + " | Cloud VPS Price Calculators",
                       "Compare cloud server specs, prices and free credit offers.", home, updated, extra=SEARCH_JS))

    search = [[r["slug"], r["title"], " ".join(
        r[k] for k in ("title", "workload_name", "category", "sub_category",
                       "top_cloud_provider", "datacenter_city", "server_region")).lower()] for r in rows]
    write("search.json", json.dumps(search, ensure_ascii=False, separators=(",", ":")))

    summaries = "".join(
        '<article class="card"><h2><a href="{}.html">{}</a></h2><p>{}: {} vCPU, {} GB RAM, {} GB NVMe in {}. '
        "{}/mo partner rate versus {}/mo on AWS/GCP.</p></article>".format(
            r["slug"], esc(r["title"]), esc(r["top_cloud_provider"]), esc(r["vcpu_cores"]),
            esc(r["ram_memory_gb"]), esc(r["nvme_storage_gb"]), esc(r["datacenter_city"]),
            money(r["partner_discounted_price"]), money(r["aws_gcp_legacy_price"]))
        for r in ranked[:500])
    emit("ai-index", page("ai-index", "Top Cloud Hosting Calculators | " + SITE_NAME,
                          "Structured summaries of cloud hosting calculators.",
                          "<h1>Top cloud hosting calculators</h1>" + summaries, updated))

    email = os.environ.get("CONTACT_EMAIL", "").strip()
    contact = ('<p>Email <a href="mailto:{0}">{0}</a> with corrections or questions.</p>'.format(esc(email))
               if email else "<p>A contact address has not been published yet.</p>")
    static = {
        "about": ("About", "<p>{} helps developers and founders compare cloud server specifications and prices. "
                  "The site is funded by affiliate commissions.</p>".format(SITE_NAME)),
        "methodology": ("Methodology", "<p>Specifications, prices, latency and SLA figures come from our dataset, "
                        "dated in the bar at the top of each page. Confirm them with the provider before buying.</p>"
                        "<p>Calculator totals multiply the partner rate by the node count. AWS/GCP savings use the listed "
                        "comparison price. The annual view is 12 months less the one-time dollar credit, where one is listed. "
                        "Taxes, overages and eligibility rules are not included. Plans may not be like-for-like.</p>"
                        "<p>Featured lists are ordered by listed savings percentage.</p>"),
        "privacy": ("Privacy", "<p>This site has no accounts, forms or analytics scripts. Your browser stores a "
                    "session flag so the offer popup appears once. The hosting provider may log requests. "
                    "Partner sites have their own privacy policies and may set cookies.</p>"),
        "contact": ("Contact", contact),
    }
    for name, (heading, content) in static.items():
        emit(name, page(name, heading + " | " + SITE_NAME, "{} page for {}.".format(heading, SITE_NAME),
                        "<h1>{}</h1>{}".format(heading, content), updated))

    write("404.html", '<!doctype html><meta charset="utf-8"><meta name="robots" content="noindex">'
                      '<title>Page not found</title><h1>Page not found</h1><a href="/">Home</a>')

    xml_head = '<?xml version="1.0" encoding="UTF-8"?>\n'
    ns = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'
    day = updated.isoformat()
    index_entries = ""
    for n in range(0, len(urls), SITEMAP_SIZE):
        name = "sitemap-%d.xml" % (n // SITEMAP_SIZE + 1)
        entries = "".join("<url><loc>%s</loc><lastmod>%s</lastmod></url>\n" % (u, day)
                          for u in urls[n:n + SITEMAP_SIZE])
        write(name, "%s<urlset %s>\n%s</urlset>\n" % (xml_head, ns, entries))
        index_entries += "<sitemap><loc>%s/%s</loc><lastmod>%s</lastmod></sitemap>\n" % (SITE_URL, name, day)
    write("sitemap_index.xml", "%s<sitemapindex %s>\n%s</sitemapindex>\n" % (xml_head, ns, index_entries))

    write(INDEXNOW_KEY + ".txt", INDEXNOW_KEY)
    bots = "".join("User-agent: %s\nAllow: /\n\n" % b
                   for b in ("*", "Googlebot", "Bingbot", "GPTBot", "PerplexityBot"))
    write("robots.txt", bots + "Sitemap: %s/sitemap_index.xml\n" % SITE_URL)
    write("llms.txt", (
        "# {name}\n\n> Cloud server price and specification comparisons. Data last updated {day}. "
        "The site earns affiliate commissions.\n\n## Key pages\n\n"
        "- [Calculator summaries]({url}/ai-index.html)\n- [Methodology]({url}/methodology.html)\n"
        "- [Sitemap index]({url}/sitemap_index.xml)\n").format(name=SITE_NAME, day=day, url=SITE_URL))

    print("Built %d pages from %d rows into %s/ (data date %s)" % (len(urls), len(rows), OUT, day))
    if datetime.date.today().isoformat() > PRICE_VALID_UNTIL:
        print("WARNING: priceValidUntil %s has passed. Check prices and update it." % PRICE_VALID_UNTIL)
    return urls


def ping(urls):
    key_url = "%s/%s.txt" % (SITE_URL, INDEXNOW_KEY)
    try:
        with urllib.request.urlopen(key_url, timeout=20) as res:
            live = res.read().decode("utf-8", "replace").strip() == INDEXNOW_KEY
    except OSError as error:
        sys.exit("ERROR: cannot read %s (%s). Deploy dist/ first." % (key_url, error))
    if not live:
        sys.exit("ERROR: the live key file does not match. Deploy dist/ first.")

    failed = 0
    for n in range(0, len(urls), 1000):
        batch = urls[n:n + 1000]
        payload = {"host": SITE_URL.split("//")[1], "key": INDEXNOW_KEY,
                   "keyLocation": key_url, "urlList": batch}
        request = urllib.request.Request(
            "https://api.indexnow.org/indexnow", data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json; charset=utf-8"}, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=30) as res:
                print("Batch %d: %d URLs, HTTP %d" % (n // 1000 + 1, len(batch), res.status))
        except OSError as error:
            failed += 1
            print("Batch %d failed: %s" % (n // 1000 + 1, error))
    if failed:
        sys.exit("%d batches failed." % failed)


if __name__ == "__main__":
    random.seed(0)
    built = build()
    if "--ping" in sys.argv[1:]:
        ping(built)

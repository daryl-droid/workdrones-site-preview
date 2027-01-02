#!/usr/bin/env python3
"""Render the static site. Edit js/config.js, then run: python3 build.py"""
from pathlib import Path
from html import escape
from html.parser import HTMLParser
import json, re, struct

ROOT = Path(__file__).resolve().parent
raw = (ROOT / "js/config.js").read_text(encoding="utf-8")
C = json.loads(raw[raw.index("window.SITE_CONFIG"):].split("=", 1)[1].strip().rstrip(";"))
TOKEN = re.compile(r"\{\{([A-Z_]+)\}\}")

B = "{{BRAND_NAME}}"
CO = "{{COMPANY_NAME}}"
P = "{{PRODUCT_NAME}}"
L = "{{PRODUCT_LINE}}"
M = "{{MANUFACTURER}}"
E = "{{CONTACT_EMAIL}}"

def sub(s):
    return TOKEN.sub(lambda m: ACTIVE[m.group(1)], s)

class Renderer(HTMLParser):
    """Write readable static text and retain bindings for runtime config changes."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out = []
        self.stack = []

    def handle_decl(self, decl):
        self.out.append("<!" + decl + ">")

    def handle_starttag(self, tag, attrs):
        rendered, extra = [], []
        for k, v in attrs:
            if v is None:
                rendered.append(k)
            else:
                rendered.append(f'{k}="{escape(sub(v), quote=True)}"')
                if TOKEN.search(v):
                    extra.append(f'data-config-{k}="{escape(v, quote=True)}"')
        all_attrs = rendered + extra
        self.out.append("<" + tag + (" " + " ".join(all_attrs) if all_attrs else "") + ">")
        if tag not in {"area","base","br","col","embed","hr","img","input","link","meta","param","source","track","wbr"}:
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()
            self.out[-1] = self.out[-1][:-1] + " />"

    def handle_endtag(self, tag):
        self.out.append(f"</{tag}>")
        if tag in self.stack:
            while self.stack:
                if self.stack.pop() == tag:
                    break

    def handle_data(self, data):
        if self.stack and self.stack[-1] == "title" and TOKEN.search(data):
            self.out[-1] = f'<title data-config-text="{escape(data, quote=True)}">'
            self.out.append(escape(sub(data), quote=False))
            return
        pos = 0
        for m in TOKEN.finditer(data):
            self.out.append(escape(data[pos:m.start()], quote=False))
            key = m.group(1)
            self.out.append(f'<span data-config="{key}">{escape(C[key], quote=False)}</span>')
            pos = m.end()
        self.out.append(escape(data[pos:], quote=False))


ZH = json.loads((ROOT / "translations/zh.json").read_text(encoding="utf-8"))

def config_for(lang):
    result = {k: v for k, v in C.items() if k != "zh"}
    if lang == "zh":
        result.update(C.get("zh", {}))
    return result

ACTIVE = config_for("en")

def translate(s):
    key = re.sub(r"\s+", " ", s).strip()
    if not key:
        return s
    if key in ZH:
        lead = s[:len(s)-len(s.lstrip())]
        trail = s[len(s.rstrip()):]
        return lead + ZH[key] + trail
    if re.search(r"[A-Za-z]", TOKEN.sub("", key)):
        raise SystemExit(f"Missing Chinese translation: {key}")
    return s

class ChineseRenderer(Renderer):
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        out = []
        for k, v in attrs.items():
            if v is not None:
                if k in ("alt", "aria-label", "title") or (tag == "meta" and k == "content" and attrs.get("name") == "description"):
                    v = translate(v)
                if k in ("href", "src", "poster", "data-src-desktop", "data-src-mobile", "data-poster-desktop", "data-poster-mobile"):
                    if re.match(r"(?:img|video|css|js)/", v):
                        v = "../" + v
                if k == "srcset":
                    v = ", ".join(("../" + part.strip()) if part.strip().startswith("img/") else part.strip() for part in v.split(","))
            out.append((k, v))
        super().handle_starttag(tag, out)

    def handle_data(self, data):
        if not self.stack or self.stack[-1] not in ("style", "script"):
            data = translate(data)
        super().handle_data(data)

def dimensions(path):
    with open(path, "rb") as f:
        if f.read(2) != b"\xff\xd8":
            raise ValueError(f"Not a JPEG: {path}")
        while True:
            marker = f.read(1)
            if not marker:
                raise ValueError(f"No JPEG size: {path}")
            if marker != b"\xff":
                continue
            kind = f.read(1)
            while kind == b"\xff":
                kind = f.read(1)
            k = kind[0]
            if k in (0xD8, 0xD9) or 0xD0 <= k <= 0xD7:
                continue
            size = struct.unpack(">H", f.read(2))[0]
            if k in (0xC0,0xC1,0xC2,0xC3,0xC5,0xC6,0xC7,0xC9,0xCA,0xCB,0xCD,0xCE,0xCF):
                data = f.read(5)
                h, w = struct.unpack(">HH", data[1:5])
                return w, h
            f.seek(size - 2, 1)

def img(name, alt, cls="", eager=False, sizes="(min-width: 1000px) 55vw, 100vw"):
    w, h = dimensions(ROOT / "img" / f"{name}.jpg")
    small = ROOT / "img" / f"{name}-sm.jpg"
    responsive = ""
    if small.exists():
        sw, _ = dimensions(small)
        responsive = f' srcset="img/{name}-sm.jpg {sw}w, img/{name}.jpg {w}w" sizes="{sizes}"'
    loading = 'fetchpriority="high"' if eager else 'loading="lazy"'
    return f'<img src="img/{name}.jpg"{responsive} alt="{escape(alt, quote=True)}" width="{w}" height="{h}" {loading} decoding="async"' + (f' class="{cls}"' if cls else "") + ">"

def figure(name, alt, cls="", caption=""):
    cap = f'<figcaption class="caption">{caption}</figcaption>' if caption else ""
    return f'<figure><div class="media {cls} reveal reveal-media">{img(name, alt)}</div>{cap}</figure>'

def video(kind):
    if kind == "hero":
        return '''<div class="hero-media">
<picture><source media="(max-width: 639px)" srcset="img/hero-takeoff-mobile-poster.jpg">
<img class="hero-poster" src="img/hero-takeoff-poster.jpg" alt="" width="1600" height="900" fetchpriority="high"></picture>
<video class="hero-video" muted autoplay loop playsinline webkit-playsinline preload="none" poster="img/hero-takeoff-poster.jpg" data-src-desktop="video/hero-takeoff.mp4" data-src-mobile="video/hero-takeoff-mobile.mp4" data-poster-desktop="img/hero-takeoff-poster.jpg" data-poster-mobile="img/hero-takeoff-mobile-poster.jpg" aria-hidden="true" tabindex="-1"></video>
</div>'''
    return f'''<div class="media portrait tall reveal">
<video muted autoplay loop playsinline webkit-playsinline preload="none" poster="img/flight-scale-poster.jpg" data-src-desktop="video/flight-scale.mp4" data-src-mobile="video/flight-scale.mp4" aria-label="{P} flying with a suspended grapple"></video>
<div class="media-control"><button class="video-toggle" type="button" data-video-toggle aria-label="Pause background video" hidden>II</button></div>
</div>'''

def actions(*items):
    return '<div class="actions">' + "".join(items) + "</div>"

def btn(href, label, style="primary", arrow=True):
    return f'<a class="btn {style}" href="{href}">{label}' + ('<span aria-hidden="true">↗</span>' if arrow else "") + "</a>"

def link(href, label):
    return f'<a class="textlink" href="{href}">{label}<span aria-hidden="true">→</span></a>'

MAIL = f'<a href="mailto:{E}">{E}</a>'
SFOC = '<div class="note"><p><strong>Flying in Canada.</strong> In Canada, flying an aircraft with a total weight over 150 kg requires a Transport Canada Special Flight Operations Certificate (SFOC). Authorized dealers can help with the SFOC application.</p></div>'
MARK = '<svg viewBox="0 0 40 40" aria-hidden="true"><path d="M5 12h30M20 12v9M9 12v17m22-17v17M9 29h22" fill="none" stroke="#f2b544" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/><circle cx="8" cy="11" r="4" fill="#f2b544"/><circle cx="32" cy="11" r="4" fill="#f2b544"/><path d="M15 23h10l-5 7z" fill="#f2b544"/></svg>'

def dropdown(id, label, items):
    links = "".join(f'<a href="{h}">{t}</a>' for h, t in items)
    return f'<li class="has-menu"><button class="nav-toggle" type="button" aria-expanded="false" aria-controls="{id}">{label}<span class="chev" aria-hidden="true">▼</span></button><div class="submenu" id="{id}" hidden>{links}</div></li>'

def nav(current):
    def a(h, t, cls=""):
        cur = ' aria-current="page"' if current == h or (h == "knowledge.html" and current.startswith("knowledge-")) else ""
        return f'<li{cls}><a href="{h}"{cur}>{t}</a></li>'
    products = dropdown("menu-products","Products",[("kf-150pro.html",P),("specs.html","Specifications"),("products.html","All products")])
    dealers = dropdown("menu-dealers","Dealers",[("dealers.html#find-a-dealer","Find a dealer"),("dealers.html#become-a-dealer","Become a dealer")])
    support = dropdown("menu-support","Support",[("support.html","Support overview"),("support.html#repairs","Repairs &amp; service"),("support.html#parts","Parts"),("support.html#warranty","Warranty"),("support.html#training","Training"),("support.html#training-education","Training &amp; Education"),("support.html#technical-support","Technical support")])
    return f'''<header class="header" id="header"><div class="navwrap">
<a class="brand" href="index.html" aria-label="{CO} home">{MARK}<span>{B}</span></a>
<div class="header-tools"><span class="lang-slot"></span><button class="menu-btn" type="button" aria-controls="nav" aria-expanded="false">Menu</button></div>
<ul class="nav" id="nav">
{products}
{a("industries.html","Applications")}
{dealers}
{support}
{a("knowledge.html","Knowledge Hub")}
{a("about.html","About")}
{a("contact.html","Contact")}
{a("dealers.html#find-a-dealer","Find a dealer",' class="nav-action"')}
</ul></div></header>'''

FOOTER = f'''<footer><div class="wrap">
<div class="footer-grid">
<div class="footer-brand"><a class="brand" href="index.html">{MARK}<span>{B}</span></a>
<p>{CO} is the Canadian distributor of the {M} {L} line. Aircraft are sold directly by {CO} and through authorized Canadian dealers.</p>
<p>{MAIL}</p></div>
<div><h3>Products</h3><ul><li><a href="kf-150pro.html">{P}</a></li><li><a href="specs.html">Specifications</a></li><li><a href="products.html">All products</a></li><li><a href="industries.html">Applications</a></li></ul></div>
<div><h3>Dealers</h3><ul><li><a href="dealers.html#find-a-dealer">Find a dealer</a></li><li><a href="dealers.html#become-a-dealer">Become a dealer</a></li><li><a href="contact.html?interest=demo">Book a Demo</a></li></ul></div>
<div><h3>Support</h3><ul><li><a href="support.html#repairs">Repairs &amp; service</a></li><li><a href="support.html#parts">Parts</a></li><li><a href="support.html#warranty">Warranty</a></li><li><a href="support.html#training">Training</a></li><li><a href="support.html#training-education">Training &amp; Education</a></li><li><a href="support.html#technical-support">Technical support</a></li></ul></div>
<div><h3>Company</h3><ul><li><a href="knowledge.html">Knowledge Hub</a></li><li><a href="about.html">About</a></li><li><a href="contact.html">Contact</a></li><li><a href="contact.html#vision">Tell us your vision</a></li></ul></div>
</div>
<div class="footer-bottom"><span>© <span id="yr">2026</span> {CO}</span><span>In Canada, flights with an aircraft over 150 kg total weight require a Transport Canada Special Flight Operations Certificate (SFOC). Authorized dealers can help with the application.</span></div>
</div></footer>'''

def cta():
    return f'''<section class="cta"><div class="wrap cta-box reveal">
<span class="eyebrow">{B} / Canada</span>
<h2>Bring heavy lifting closer to home.</h2>
<p>Talk to {B} directly or find an authorized Canadian dealer to see the {P}. You can also ask us about representing the {L} line in your region.</p>
{actions(btn("contact.html?interest=sales","Contact sales"),btn("dealers.html#find-a-dealer","Find a dealer","ghost",False),btn("dealers.html#become-a-dealer","Become a dealer","ghost",False))}
</div></section>'''

def pagehero(eyebrow, title, lead, extra=""):
    return f'<section class="page-hero"><div class="wrap"><span class="eyebrow">{eyebrow}</span><h1>{title}</h1><p class="lead">{lead}</p>{extra}</div></section>'

def head(eyebrow, title, text=""):
    return f'<div class="head reveal"><span class="eyebrow">{eyebrow}</span><h2>{title}</h2>' + (f'<p class="lead">{text}</p>' if text else "") + "</div>"

ICONS = {
"pipeline": '<path d="M20 100h65l35-35h100l30 30h50"/><path d="M20 124h75l35-35h80l30 35h60"/><path d="M85 94v36m30-77v36m80-36v36m30 36v36"/><path d="M20 143h280"/>',
"powerline": '<path d="M145 20l-23 125m33-125 23 125M110 48h100M98 76h124M126 125h68M132 90l40 35m-40 0 40-35M140 48l30 42m-30 0 20-42"/><path d="M10 66q50 34 88-18m112 0q50 48 100 2M10 103q44 20 88-27m124 0q40 30 88 0"/>',
"forestry": '<path d="M65 137 95 72l-17 0 29-47 29 47h-17l31 65zM210 137l30-64h-17l28-48 28 48h-17l30 64zM150 142l-25 0 22-40h-13l22-37 22 37h-13l23 40zM95 137v15m143-15v15M40 152h250"/>',
"seedling": '<path d="M118 28h84l-10 16h-64z"/><path d="M128 44v10m64-10v10"/><path d="M160 54v62"/><path d="M160 86c-18-2-30-14-32-30 18 0 30 10 32 30z"/><path d="M160 78c16-2 28-12 30-28-16 0-28 10-30 28z"/><path d="M148 116h24l8 28h-40z"/><path d="M70 150h180"/><path d="M96 150v-8m128 8v-8"/>',
"highlead": '<path d="M20 140 78 48l40 52 46-62 56 70 80-28"/><path d="M78 48 250 78"/><path d="M164 62v28"/><path d="M150 90h28v22h-28z"/><path d="M20 150h280"/>',
"fireguard": '<path d="M36 132c40-28 70-18 104-8s78 8 144-22"/><path d="M28 150c48-22 86-10 124 0s86 6 140-18"/><path d="M150 36c6 22 28 28 28 50a28 28 0 0 1-56 0c0-14 8-22 14-32 0 12 6 16 8 18-2-14 2-24 6-36z"/>',
"spreading": '<path d="M124 34h72l-12 46h-48z"/><path d="M148 80h24v16h-24z"/><path d="M160 96v10"/><circle cx="160" cy="116" r="10"/><path d="M160 116 118 146m42-30 42 30m-42-30v34"/><path d="M96 150h18m28 0h18m28 0h18m28 0h18"/>',
"construction": '<path d="M45 145V65h90v80m-90-60h90M45 105h90M70 45v100m40-100v100M170 145V25m-70 15h190m-120-15-70 15m70-15 120 15M260 40v45m-12 0h24v20h-24zM25 145h275M155 145v-40h65"/>',
"camps": '<path d="M30 140 115 45l85 95zM115 45v95m-35 0 35-55 35 55M195 140l50-62 55 62zM245 78v62M15 140h290M230 35a12 12 0 1 0 24 0a12 12 0 1 0-24 0"/>',
"wildfire": '<path d="M160 20c8 35 55 46 55 85a55 55 0 0 1-110 0c0-25 15-39 26-54 0 23 10 28 16 30-5-25 3-43 13-61zM160 91c5 18 25 22 25 37a25 25 0 0 1-50 0c0-14 17-23 25-37z"/><path d="M35 145h55m140 0h55"/>'
}
USES = [
("seedling","Seedling delivery","Fly tree seedlings to remote planting sites.","Planting crews often work where seedlings are hard to bring in by road or on foot. The " + P + " can fly tree seedlings to remote planting sites, so the stock reaches the crew where the planting is being done."),
("highlead","High-lead logging","Fly the line or cable across a valley so crews do not have to carry it on foot.","In high-lead logging, the line or cable has to be taken across a valley. Flying it across means crews do not carry it on foot. The block alone is about 80 lb (roughly 36 kg), well within the 180 kg rated payload."),
("pipeline","Pipeline","Move pipe fittings, tools, and supplies along rights-of-way and across steep ground.","Pipeline crews often need to move fittings, tools, and supplies along the right-of-way and up or down steep slopes. Carrying these loads by air can reduce the hauling and manual carrying needed on difficult ground."),
("powerline","Powerline","Carry hardware, tools, and materials to towers and structures vehicles cannot easily reach.","Towers and structures are often built or maintained where vehicles cannot get close. A cargo drone can carry hardware, tools, and materials to the work site and bring equipment back out."),
("forestry","Forestry &amp; logging","Deliver equipment and supplies past the end of the road, into cut blocks and remote bush.","Crews working in cut blocks and remote bush often need equipment and supplies brought in past the end of the road. Flying loads in can reduce repeated trips over rough ground."),
("spreading","Spreading fertilizer and seed into cut blocks","Spread fertilizer and seed into cut blocks.","Fertilizer and seed can be spread into cut blocks from the air. A 200 L spreader for the " + P + " is coming soon."),
("fireguard","Fire guard construction support","Carry tools and materials used to build fire guards.","Building a fire guard means moving tools and materials along a line that can be slow to reach on foot. The " + P + " can carry those loads to the crew working on the guard."),
("construction","Construction","Move materials to slopes, excavations, rooftops, and other areas with limited access.","On construction sites, materials sometimes need to reach rooftops, excavations, slopes, or areas blocked by other work. The " + P + " offers another way to move loads to these areas."),
("camps","Remote camps","Carry supplies to camps where road access is limited or deliveries are difficult.","Camps away from road access depend on deliveries that can be delayed by weather, road conditions, or distance. A cargo drone can help move supplies when other options are slow or unavailable."),
("wildfire","Wildfire support","Carry a water bucket for initial attack and hot-spot work, or haul hose, pumps, and gear.","A water bucket configuration can be used for initial attack and hot-spot work. The aircraft can also haul hose, pumps, and gear to fire crews on steep or remote ground. Ask an authorized dealer about the available firefighting configuration.")
]

def gallery():
    out = []
    for i, (slug, title, short, _) in enumerate(USES):
        out.append(f'''<a class="use reveal" href="industries.html#{slug}"><span class="use-index">{i+1:02d}</span><span class="arrow" aria-hidden="true">↗</span><div class="use-visual"><svg viewBox="0 0 320 160" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{ICONS[slug]}</svg></div><div><h3>{title}</h3><p>{short}</p></div></a>''')
    return '<div class="gallery">' + "".join(out) + "</div>"

def lineup():
    return f'''<div class="lineup">
<a class="product reveal" href="kf-150pro.html"><div class="product-info"><span class="tag live">Heavy-lift cargo</span><h3>{P}</h3><p>Suspended cargo transport for demanding industrial sites.</p><span class="textlink">Explore {P} →</span></div>
<div class="product-img">{img("kf150pro-flight",f"{P} in flight above autumn forest",cls="flight-pos",sizes="(min-width: 1000px) 60vw, 100vw")}</div></a>
<div class="lineup-side">
<div class="soon reveal"><span class="tag">{L} line</span><h3>More models coming</h3><p>Additional cargo aircraft will be announced here when details are available.</p></div>
<div class="soon reveal"><span class="tag">Agricultural aircraft</span><h3>More models coming</h3><p>Contact {B} for updates on future agricultural drones for Canada.</p>{link("contact.html","Contact us")}</div>
</div></div>'''

def spreader_card():
    return f'''<section class="section accessory" id="spreader"><div class="wrap">
<div class="spreader-card reveal">
<div class="spreader-copy"><span class="tag">Coming soon</span><h2>200 L spreader — coming soon</h2>
<p class="lead">A 200 L spreader for the {P} is coming soon.</p>
<p>Interchangeable metering rollers for different materials, such as seed, fertilizer, and granules.</p>
{link("industries.html#spreading","Spreading fertilizer and seed into cut blocks")}</div>
<div class="spreader-photos">
<figure><div class="media">{img("kf150pro-200l-spreader", f"{P} fitted with the 200 L spreader, showing the white hopper and spinner disc", sizes="(min-width: 1000px) 28vw, 100vw")}</div><figcaption class="caption">The 200 L spreader fitted to the {P}.</figcaption></figure>
<figure><div class="media">{img("kf150pro-200l-spreader-rollers", f"Front view of the {P} with the 200 L spreader, with interchangeable metering rollers laid out in front", sizes="(min-width: 1000px) 32vw, 100vw")}</div><figcaption class="caption">Interchangeable metering rollers for different materials, such as seed, fertilizer, and granules.</figcaption></figure>
</div></div></div></section>'''

def field_videos():
    clips = [
        ("CB5yKhzAAPc", "Heavy-lift drone carrying a suspended steel frame at a mountain construction site", "Carrying a suspended steel frame on a mountain construction site."),
        ("KjOpHubWZ7Q", "Heavy-lift drone in a flight demonstration with a suspended load", "Flight demonstration with a suspended load."),
    ]
    cards = "".join(
        f'''<figure class="clip reveal"><div class="clip-frame"><iframe src="https://www.youtube-nocookie.com/embed/{vid}" title="{escape(title, quote=True)}" loading="lazy" referrerpolicy="strict-origin-when-cross-origin" allow="accelerometer; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share" allowfullscreen></iframe></div><figcaption class="caption">{cap}</figcaption></figure>'''
        for vid, title, cap in clips
    )
    return f'''<section class="section" id="field-video"><div class="wrap">
{head("In the field","Heavy-lift flight with a suspended load.","Short clips of a heavy-lift cargo drone carrying a load on a suspended line.")}
<div class="clips">{cards}</div>
</div></section>'''


def fire_section(id="firefighting"):
    return f'''<section class="section fire" id="{id}"><div class="wrap split">
<div class="split-copy reveal"><span class="eyebrow">Wildfire &amp; firefighting support</span>
<h2>Support for crews on difficult ground.</h2>
<p class="lead">With a water bucket configuration, the {P} can support initial attack and hot-spot work.</p>
<p>It can also haul hose, pumps, and gear to fire crews working on steep or remote ground. Contact an authorized dealer to discuss the available firefighting equipment for your operation.</p>
{actions(btn("dealers.html#find-a-dealer","Find a dealer"),btn("specs.html","View specifications","ghost",False))}
</div>
<div class="split-media">{figure("firefighting-bucket-forest","Heavy-lift drone carrying a red water bucket over forest and releasing water","portrait","Water bucket carried on a suspended line.")}</div>
</div></section>'''

CHARGE_SVG = '''<svg viewBox="0 0 400 400" fill="none" aria-hidden="true">
<defs><linearGradient id="chargeGradient" x1="90" y1="60" x2="310" y2="340" gradientUnits="userSpaceOnUse"><stop stop-color="#ffe0a0"/><stop offset="1" stop-color="#c7841c"/></linearGradient><linearGradient id="batteryBody" x1="120" x2="280" y1="100" y2="300" gradientUnits="userSpaceOnUse"><stop stop-color="#34373b"/><stop offset=".5" stop-color="#16181a"/><stop offset="1" stop-color="#292b2e"/></linearGradient></defs>
<circle cx="200" cy="200" r="174" stroke="#ffffff" stroke-opacity=".08"/>
<circle cx="200" cy="200" r="145" stroke="#ffffff" stroke-opacity=".1" stroke-dasharray="2 9"/>
<path d="M200 26a174 174 0 1 1-164 116" stroke="url(#chargeGradient)" stroke-width="2" stroke-linecap="round"/>
<rect x="172" y="83" width="56" height="18" rx="5" fill="#77736b"/>
<rect x="125" y="101" width="150" height="211" rx="22" fill="url(#batteryBody)" stroke="#77797b" stroke-width="1.5"/>
<path d="m211 151-43 64h29l-9 53 46-70h-31z" fill="url(#chargeGradient)"/>
<rect x="145" y="286" width="110" height="5" rx="2.5" fill="#e8b453"/>
</svg>'''

def features():
    return f'''
<section class="section feature" id="payload"><div class="wrap feature-inner">
<div class="feature-copy reveal"><span class="eyebrow">01 / Payload</span><div class="number">180<small>kg</small></div>
<h2>Lift more. Carry less by hand.</h2>
<p>Carry heavy materials across ground that slows crews and vehicles. The suspended transport system is designed for moving cargo to difficult sites.</p>
<p class="footnote">Maximum payload at or below 1,000 m above sea level. Available payload decreases with altitude.</p>
{link("specs.html#altitude","View payload and altitude limits")}</div>
<div class="feature-media-wrap">{figure("kf150pro-lift",f"{P} carrying a red bucket on a suspended line above trees","feature-media","Suspended bucket lift during a field demonstration.")}</div>
</div></section>

<section class="section feature reverse" id="lifting"><div class="wrap feature-inner">
<div class="feature-copy reveal"><span class="eyebrow">02 / Lifting system</span><div class="number">10<small>m</small></div>
<h2>Set the load down. Release from the air.</h2>
<p>A lifting rope and transport release assembly carry cargo beneath the aircraft. Anti-sway helps manage load movement, and the operator can release the load once it is on the ground and the rope is slack.</p>
{link("kf-150pro.html#lifting-details","Explore the lifting system")}</div>
<div class="feature-media-wrap">{video("second")}</div>
</div></section>

<section class="section feature" id="protection"><div class="wrap feature-inner">
<div class="feature-copy reveal"><span class="eyebrow">03 / Protection</span><div class="number">IP65</div>
<h2>Prepared for outdoor work.</h2>
<p>The aircraft has a dust and water protection rating for work on industrial and remote sites.</p>
<p class="footnote">IP65 applies to the aircraft, excluding the intelligent battery and transport device.</p>
{link("specs.html","View specifications")}</div>
<div class="feature-media-wrap">{figure("kf150pro-ground-front",f"{P} on the ground, viewed from the front","feature-media")}</div>
</div></section>

<section class="section feature reverse charging" id="charging"><div class="wrap feature-inner">
<div class="feature-copy reveal"><span class="eyebrow">04 / Fast charging</span><div class="number">~8<small>min</small></div>
<h2>Get ready for the next flight.</h2>
<p>Fast charging takes the intelligent battery from 30% to 95%, helping crews prepare for the next lift.</p>
{link("specs.html","See battery specifications")}</div>
<div class="feature-media-wrap"><div class="charge-art reveal">{CHARGE_SVG}</div></div>
</div></section>'''

PROVINCES = [
("BC","British Columbia"),("AB","Alberta"),("SK","Saskatchewan"),("MB","Manitoba"),
("ON","Ontario"),("QC","Quebec"),("NB","New Brunswick"),("NS","Nova Scotia"),
("PE","Prince Edward Island"),("NL","Newfoundland and Labrador"),
("YT","Yukon"),("NT","Northwest Territories"),("NU","Nunavut")
]

def regions():
    out = []
    for code, name in PROVINCES:
        if code == "AB":
            out.append('<div class="region active" data-region="AB"><span class="code">AB / ALBERTA</span><h3>{{DEALER_NAME}}</h3><p>Dealer for Alberta</p><a href="mailto:{{DEALER_EMAIL}}">{{DEALER_EMAIL}}</a></div>')
        else:
            out.append(f'<div class="region" data-region="{code}"><span class="code">{code}</span><h3>{name}</h3><p>Dealer coming soon</p><a href="contact.html?region={code}">Contact us →</a></div>')
    return '<div class="regions" id="regions">' + "".join(out) + "</div>"

pages = {}

pages["index.html"] = ("", f"{CO} — Canadian distributor of the {M} {P} heavy-lift cargo drone.", f'''
<section class="hero" id="top">
{video("hero")}
<div class="wrap hero-content">
<div class="hero-lower">
<div><span class="eyebrow">{M} / Canada</span><h1>{P}</h1></div>
<div class="hero-right"><p class="hero-sub">Heavy lifting, beyond the road.</p><p class="hero-desc lead">A heavy-lift cargo drone for the places where moving materials is the hardest part of the job.</p>
{actions(btn("contact.html?interest=sales","Contact sales"),btn("kf-150pro.html",f"Explore {P}","ghost",False))}</div>
</div></div>
<div class="hero-bottom"><a href="#intro">Scroll to explore ↓</a><button class="video-toggle" type="button" data-video-toggle aria-label="Pause background video" hidden>II</button></div>
</section>

<section class="intro" id="intro"><div class="wrap">
<span class="eyebrow reveal">Built for the work</span>
<h2 class="reveal" style="margin-top:20px">Some loads are hard to move.<br><span>The ground doesn't have to decide how.</span></h2>
<div class="intro-grid reveal"><p class="lead">The {P} carries cargo by air to steep, remote, and hard-to-reach sites.</p>
<div><p class="lead">{B} is the Canadian distributor of the {M} {L} line. We sell the aircraft directly and through authorized dealers, who also support the crews using them.</p></div></div>
</div></section>

{features()}
{fire_section()}

<section class="section" id="applications"><div class="wrap">
{head("Applications","Where the work takes you.","Oil and gas and forestry are key industries we work with. From pipeline rights-of-way to remote planting sites, the same problem comes up: getting equipment and materials to the people who need them.")}
{gallery()}
</div></section>

<section class="section" id="products" style="padding-top:0"><div class="wrap">
{head("Our products",f"The {L} line in Canada.")}
{lineup()}
</div></section>

<section class="section" style="padding-top:0"><div class="wrap">
{head("Dealer support","Support through your local dealer.")}
<div class="grid g3 support-grid">
<a class="card reveal" href="support.html#training"><span class="card-num">01</span><h3>Training</h3><p>Learn about the aircraft, its lifting system, and how to prepare for a flight.</p><span class="textlink">Explore training →</span></a>
<a class="card featured-card reveal" href="support.html#repairs"><span class="card-num">02</span><h3>Repairs &amp; service</h3><p>Contact your dealer or {B} about an aircraft that needs repair or service.</p><span class="textlink">Repairs &amp; service →</span></a>
<a class="card reveal" href="support.html#parts"><span class="card-num">03</span><h3>Parts &amp; warranty</h3><p>Your authorized dealer is the starting point for replacement parts and warranty questions.</p><span class="textlink">Parts &amp; warranty →</span></a>
</div></div></section>
{cta()}
''')

pages["kf-150pro.html"] = (P, f"Explore the {M} {P}: lifting system, sensing, firefighting support, and specifications.", f'''
{pagehero(f"{M} / Heavy-lift cargo",P,"A cargo drone with a suspended transport and lifting system for moving heavy loads to places that are hard to reach from the ground.",actions(btn("contact.html?interest=sales","Contact sales"),btn("contact.html?interest=quote","Get a quote","ghost",False),btn("specs.html","View specifications","ghost",False))+f'<div class="media banner">{img("kf150pro-flight",f"{P} in flight",eager=True,sizes="100vw")}</div>')}

<section class="section"><div class="wrap split">
<div class="split-media">{figure("kf150pro-ground-rear",f"{P} on the ground, rear view","wide")}</div>
<div class="split-copy reveal"><span class="eyebrow">Overview</span><h2>Designed around the load.</h2>
<p class="lead">Four arms and eight propellers in a coaxial layout lift the {P} and its cargo. The aircraft has dual-redundant power and energy systems.</p>
<p>The folding airframe and folding propellers help prepare the aircraft for transport between sites.</p></div>
</div></section>

<section class="section" id="lifting-details" style="padding-top:0"><div class="wrap split">
<div class="split-copy reveal"><span class="eyebrow">Lifting &amp; release</span><h2>From pickup to set-down.</h2>
<p class="lead">Cargo travels on a lifting rope attached beneath the aircraft.</p>
<ul class="detail-list">
<li>The lifting system can check the weight of the load as it leaves the ground.</li>
<li>Anti-sway helps manage load swing during a lift.</li>
<li>The Release Hook control releases the load once it is on the ground and the rope is slack.</li>
<li>An emergency auto-release can drop the rope if it becomes entangled. It is for emergency use only.</li>
</ul></div>
<div class="split-media">{figure("kf150pro-hook-underside",f"Underside of the {P} showing the landing gear and lifting hook","portrait")}</div>
</div></section>

<section class="section" style="padding-top:0"><div class="wrap split">
<div class="split-media">{figure("kf150pro-scale",f"{P} hovering above a person standing in a field, showing the aircraft's scale","portrait","Field demonstration showing the aircraft above a ground crew member.")}</div>
<div class="split-copy reveal"><span class="eyebrow">Sensing &amp; positioning</span><h2>Awareness of the site around it.</h2>
<p class="lead">Rotating obstacle-avoidance radar, terrain-following radar, and LiDAR help the aircraft sense obstacles and terrain.</p>
<p>RTK high-precision positioning supports planned routes. The front camera uses a virtual gimbal and supports low-light night vision.</p>
{link("specs.html","Read the full specifications")}</div>
</div></section>

{spreader_card()}
{fire_section()}
<section class="section"><div class="wrap">{SFOC}</div></section>
{cta()}
''')

pages["products.html"] = ("Products", f"Explore the {M} {L} line distributed in Canada by {CO}.", f'''
{pagehero("Products","Aircraft for demanding work.",f"{B} distributes the {M} {L} line in Canada. Explore the {P}, with more models to be announced.",actions(btn("contact.html?interest=sales","Contact sales"),btn("dealers.html#find-a-dealer","Find a dealer","ghost",False)))}
<section class="section"><div class="wrap">{lineup()}</div></section>
{spreader_card()}
<section class="section" style="padding-top:0"><div class="wrap split">
<div>{head("Choosing an aircraft","Start with the job.","The load, the site, and the distance all matter. "+B+" or an authorized dealer can help determine whether the "+P+" fits your work.")}</div>
<div>{actions(btn("industries.html","Explore applications"),btn("specs.html","View specifications","ghost",False))}</div>
</div></section>
{cta()}
''')

SPECS = [
("Model",P),("Manufacturer",M),("Aircraft type","Large multi-rotor UAV"),
("Structure layout","4-axis, 8-propeller (coaxial)"),
("Maximum payload mass","180 kg"),
("Empty weight","115 kg (equipped with transport system, including battery)"),
("Dimensions, folded","1380 × 1230 × 990 mm (±20 mm)"),
("Dimensions, unfolded","3820 × 3730 × 990 mm (±20 mm)"),
("Maximum wheelbase","2768 mm (±20 mm)"),
("Lifting rope","10 m lifting rope and transport release assembly"),
("Anti-sway function","Supported"),
("Hovering time, no load","16 min"),
("Hovering time, full load","4 min 40 s"),
("Propellers","1778 mm (70 inch), carbon fibre, folding"),
("Intelligent battery","18S 2565 Wh, 16.2 kg"),
("Fast charging","Approximately 8 minutes (30% to 95%)"),
("Remote control","RC8P intelligent remote control with 8-inch touch display"),
("Protection rating","IP65 (excluding the intelligent battery and transport device)"),
("Transport system operating temperature","0°C to 40°C")
]
ALT = [("Up to 1000 m","180 kg"),("1000–2000 m","160 kg"),("2000–2500 m","140 kg"),("2500–3000 m","120 kg"),("3000–3500 m","100 kg"),("3500–4500 m","80 kg")]

pages["specs.html"] = (f"{P} specifications",f"Specifications for the {M} {P} from the manufacturer's documentation.",f'''
{pagehero(f"{P} / Specifications","Specifications.",f"Technical figures for the {P}, from the {M} user manual (V1.1) and the {P} operator's manual.",actions(btn("contact.html?interest=sales","Contact sales"),btn("kf-150pro.html","Explore "+P,"ghost",False)))}
<section class="section light"><div class="wrap spec-layout">
<div class="sticky">{head("Aircraft","Technical details.")}</div>
<div class="table-wrap"><table><tbody>{"".join(f'<tr><th scope="row">{k}</th><td>{v}</td></tr>' for k,v in SPECS)}</tbody></table></div>
</div></section>
<section class="section" id="altitude"><div class="wrap spec-layout">
<div class="sticky">{head("Operating limits","Payload and altitude.","Safe transport payload depends on the altitude above sea level where the aircraft is working.")}</div>
<div><div class="table-wrap"><table><thead><tr><th scope="col">Altitude above sea level</th><th scope="col">Maximum safe operating payload</th></tr></thead><tbody>{"".join(f"<tr><td>{a}</td><td>{b}</td></tr>" for a,b in ALT)}</tbody></table></div>
<p class="small mt">The manufacturer measured these figures with 7024 propellers and a 38 Ah battery, in a light breeze and clear weather at 21°C. The maximum safe operating altitude is 4500 m above sea level.</p></div>
</div></section>
<section class="section" style="padding-top:0"><div class="wrap">{SFOC}</div></section>
{cta()}
''')

apps = "".join(
    f'<article class="application reveal" id="{slug}"><div><span class="eyebrow">{i+1:02d}</span><h2 style="margin-top:12px">{"Wildfire &amp; firefighting support" if slug=="wildfire" else title}</h2></div>'
    f'<div><p class="lead">{long}</p>{link("industries.html#firefighting-support","Explore firefighting support") if slug=="wildfire" else link("products.html#spreader","See the 200 L spreader") if slug=="spreading" else link("dealers.html#find-a-dealer","Find a dealer")}</div></article>'
    for i,(slug,title,_,long) in enumerate(USES)
)

pages["industries.html"] = ("Applications",f"Applications for the {P}: seedling delivery, high-lead logging, pipeline, powerline, forestry, spreading fertilizer and seed into cut blocks, fire guard construction support, construction, remote camps, and wildfire support.",f'''
{pagehero("Applications","Made for difficult access.",f"Explore how the {P} can move heavy materials to places that are difficult to reach from the ground. Oil and gas and forestry are key industries we work with.",'<div class="anchors">'+"".join(f'<a href="#{s}">{t}</a>' for s,t,_,_ in USES)+"</div>")}
<section class="section featured-use" id="seedling-feature"><div class="wrap split">
<div class="split-copy reveal"><span class="eyebrow">Seedling delivery</span><h2>Fly tree seedlings to remote planting sites.</h2>
<p class="lead">Seedling delivery is a major use in forestry. Planting crews often work where seedlings are hard to bring in by road or on foot.</p>
<p>The {P} can fly tree seedlings to remote planting sites, so the stock reaches the crew where the planting is being done.</p>
{link("#seedling","See seedling delivery")}</div>
<div class="split-media"><div class="use-visual feature-icon reveal"><svg viewBox="0 0 320 160" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{ICONS["seedling"]}</svg></div></div>
</div></section>
<section class="section" style="padding-top:0"><div class="wrap">{gallery()}</div></section>
<section class="section" style="padding-top:0"><div class="wrap">{apps}</div></section>
{fire_section("firefighting-support")}
<section class="section"><div class="wrap split"><div>{head("Planning a lift","Every site is different.","Load weight, altitude, terrain, and the people working nearby all affect how a lift is planned. Tell us your vision and {{BRAND_NAME}} will follow up directly or connect you with an authorized dealer.")}{actions(btn("contact.html#vision","Tell us your vision"))}</div><div>{SFOC}</div></div></section>
{cta()}
''')

options = "".join(f'<option value="{c}">{n}</option>' for c,n in PROVINCES)
benefits = [
("Protected territory","Discuss a protected sales territory for your dealership with "+B+"."),
("Routed leads",f"{B} routes customer inquiries to dealers in the relevant region."),
("Training","Receive training on the aircraft and its lifting system to support your customers."),
("Parts and warranty support","Work with "+B+" on spare parts and warranty support for the aircraft you sell."),
("Demo units","Discuss access to demo units for showing prospective customers how the aircraft works.")
]
benefit_html = "".join(f'<div class="card reveal"><span class="card-num">0{i+1}</span><h3>{t}</h3><p>{d}</p></div>' for i,(t,d) in enumerate(benefits))
pages["dealers.html"] = ("Dealers",f"Find a {B} dealer in Canada or become a dealer for the {M} {L} line.",f'''
{pagehero("Dealer network","Local dealers. Across Canada.",f"{B} sells the {M} {L} line directly and through authorized Canadian dealers. Dealers sell the aircraft, arrange demonstrations, and support customers in their region.",'<div class="anchors"><a href="#find-a-dealer">Find a dealer</a><a href="#become-a-dealer">Become a dealer</a></div>')}
<section class="section" id="find-a-dealer"><div class="wrap">
{head("Find a dealer","Connect with a dealer near you.","Our dealer network is growing. If your province or territory does not yet have a dealer, contact us.")}
<label class="filter"><span>Filter by province or territory</span><select id="region-filter"><option value="">All provinces and territories</option>{options}</select></label>
{regions()}
</div></section>

<section class="section fire" id="become-a-dealer"><div class="wrap">
{head("Become a dealer",f"Represent the {L} line in your region.","We are looking for Canadian businesses that know their local industries and want to offer heavy-lift cargo drones to contractors.")}
<div class="grid g3">{benefit_html}
<div class="card featured-card reveal"><span class="card-num">06</span><h3>Talk with us</h3><p>Tell us about your business, your customers, and the region you serve.</p>{link("contact.html?interest=dealer","Become a dealer")}</div></div>
</div></section>

<section class="section"><div class="wrap">
{head("How it starts","Getting to know your business.")}
<div class="grid g3">
<div class="card reveal"><span class="card-num">01</span><h3>Tell us your vision</h3><p>Share where you work, the customers you serve, and what you would like to offer them.</p></div>
<div class="card reveal"><span class="card-num">02</span><h3>Book a Demo</h3><p>See the {P}, its lifting system, and how it handles a suspended load.</p></div>
<div class="card reveal"><span class="card-num">03</span><h3>Discuss the dealership</h3><p>Talk through territory, training, parts, warranty, and how to support customers in your area.</p></div>
</div>
{actions(btn("contact.html?interest=dealer","Tell us your vision"),btn("contact.html?interest=demo","Book a Demo","ghost",False))}
</div></section>
''')

support_items = [
("parts","02 / Parts","Parts",f'<p class="lead">Contact your authorized dealer for replacement parts and accessories for the {P}.</p><p>When getting in touch, include the component you need and, if available, the aircraft serial number.</p>',"parts","Ask about parts"),
("warranty","03 / Warranty","Warranty",f'<p class="lead">Authorized dealers handle warranty questions with support from {B}.</p><p>Contact the dealer who supplied your aircraft for the warranty terms that apply to it.</p>',"warranty","Ask about warranty"),
("training","04 / Training","Training",'<p class="lead">Dealers receive training on the aircraft and its lifting system. Customers can ask their dealer about operator training.</p><p>Contact your dealer for current training arrangements and availability.</p>',"training","Ask about training"),
("technical-support","05 / Technical support","Technical support",f'<p class="lead">Detailed technical support information will be added here.</p><p>For technical questions now, contact your authorized dealer or {B}.</p>',"technical","Contact technical support")
]
support_html = "".join(
 f'<section class="support-row" id="{id}"><div class="reveal"><span class="eyebrow">{ey}</span><h2 style="margin:16px 0 20px">{t}</h2></div><div class="reveal">{body}{link("contact.html?interest="+q,label)}</div></section>'
 for id,ey,t,body,q,label in support_items
)
pages["support.html"] = ("Support",f"Repairs, parts, warranty, training, and technical support for the {P} through {B} and authorized Canadian dealers.",f'''
{pagehero("Support","Support after delivery.",f"Find help with repairs, parts, warranty, and training for your {P}. Your authorized dealer is the first point of contact.",'<nav class="anchors" aria-label="Support topics"><a href="#repairs">Repairs &amp; service</a><a href="#parts">Parts</a><a href="#warranty">Warranty</a><a href="#training">Training</a><a href="#training-education">Training &amp; Education</a><a href="#technical-support">Technical support</a><a href="#canada">Flying in Canada</a></nav>')}

<div class="wrap" style="padding-top:30px">
<section class="support-row" id="repairs"><div class="reveal"><span class="eyebrow">01 / Service</span><h2 style="margin:16px 0 20px">Repairs &amp; service</h2><p class="lead">For aircraft that need inspection, repair, or maintenance.</p></div>
<div class="repair-panel reveal"><h3>Request a repair or service</h3><p>Contact your authorized dealer or {B} to describe the issue. Details about repair and service arrangements will be added here.</p>{actions(btn("contact.html?interest=repairs","Contact about repairs","gold"))}</div></section>
{support_html}
<section class="support-row" id="training-education"><div class="reveal"><span class="eyebrow">Training &amp; Education</span><h2 style="margin:16px 0 20px">Training &amp; Education</h2></div><div class="reveal"><p class="lead">{B} aims to partner with universities, colleges and schools to train young people as heavy-lift drone pilots and technicians.</p><p>Universities, colleges and schools interested in this work are invited to get in touch.</p>{link("contact.html?interest=training","Get in touch")}</div></section>
<section class="support-row" id="canada" style="border-bottom:1px solid var(--line)"><div><span class="eyebrow">06 / Operations</span><h2 style="margin:16px 0 20px">Flying in Canada</h2></div><div>{SFOC}</div></section>
</div>
<div style="height:76px"></div>
{cta()}
''')

pages["about.html"] = ("About",f"About {CO}, the Canadian distributor of the {M} {L} line.",f'''
{pagehero("About "+B,"Heavy-lift flight for Canadian industry.",f"{CO} is the Canadian distributor of the {M} {L} line of cargo drones.",f'<div class="media banner">{img("kf150pro-ground-rear",f"{P} heavy-lift cargo drone",eager=True,sizes="100vw")}</div>')}
<section class="section"><div class="wrap split">
<div class="split-copy reveal"><span class="eyebrow">Our role</span><h2>Introducing the aircraft. Building the dealer network.</h2></div>
<div class="split-copy reveal"><p class="lead">We bring the {L} line to Canadian businesses and support the dealers who represent it locally.</p><p>{B} sells the aircraft directly and through its dealers. Dealers hold demonstrations and work directly with customers, and {B} supports them with training, parts, and warranty support.</p></div>
</div></section>
<section class="section" style="padding-top:0"><div class="wrap">
{figure("kf150pro-zhongce-cover",f"Close-up of the {P} body cover with the {M} marking","wide")}
</div></section>
{cta()}
''')

interests = [
("sales","Contacting sales"),("quote","Requesting a quote"),("demo","Booking a demo"),("dealer","Becoming a dealer"),("product",f"The {P}"),
("repairs","Repairs & service"),("parts","Parts"),("warranty","Warranty"),
("training","Training"),("technical","Technical support"),("sfoc","SFOC application"),("other","Something else")
]
interest_html = "".join(f'<option value="{v}">{t}</option>' for v,t in interests)
pages["contact.html"] = ("Contact",f"Contact {CO} about the {P}, a demonstration, or becoming a dealer.",f'''
{pagehero("Contact","Tell us your vision.","Let us know what you need to move, where the work is, or how you would like to represent the "+L+" line. We will follow up directly or connect you with an authorized dealer.")}
<section class="section" id="vision"><div class="wrap split" style="align-items:start">
<div class="reveal"><span class="eyebrow">Get in touch</span><h2 style="font-size:clamp(2rem,4vw,3rem)">Start a conversation.</h2>
<a class="contact-mail" href="mailto:{E}">{E}</a>
<p class="mt">You can buy the {P} directly from {B} or through an authorized Canadian dealer. Contact either to arrange a demonstration.</p>
{link("dealers.html#find-a-dealer","Find a dealer")}
<div class="mt-lg">{SFOC}</div></div>
<div class="card reveal">
<form id="demo-form">
<div class="form-grid">
<label class="field">Name<input id="name" name="name" autocomplete="name" required></label>
<label class="field">Company<input id="company" name="company" autocomplete="organization"></label>
<label class="field">Email<input id="email" name="email" type="email" autocomplete="email" required></label>
<label class="field">Phone (optional)<input id="phone" name="phone" type="tel" autocomplete="tel"></label>
</div>
<label class="field">Province or territory<select id="region" name="region"><option value="">Select a province or territory</option>{options}</select></label>
<label class="field">I am interested in<select id="interest" name="interest">{interest_html}</select></label>
<label class="field">Tell us your vision<textarea id="message" name="message" required></textarea></label>
<p class="small">This preview form does not send or store information. Please email {MAIL} directly.</p>
<button class="btn primary" type="submit">Continue</button>
<p id="form-status" role="status" aria-live="polite" hidden></p>
</form>
</div></div></section>
''')


TC_SPECIAL = "https://tc.canada.ca/en/aviation/drone-safety/drone-pilot-licensing/get-permission-special-drone-operations"
TC_MEDIUM = "https://tc.canada.ca/en/aviation/drone-safety/drone-pilot-licensing/get-permission-special-drone-operations/higher-risk-environments"

# Knowledge Hub field-tip articles. Inserted into build.py before the page loop.

def guide_links(items):
    return '<ul class="guide-links">' + "".join(f'<li><a href="{h}">{t}</a></li>' for h, t in items) + "</ul>"

SERIES_NOTE = '<p class="note-inline">Figures in this article come from field experience with the KF-150 series. Thresholds and settings can differ on the ' + P + ', so check the ' + P + ' manual before relying on them.</p>'

TC_CARS = "https://tc.canada.ca/en/aviation/drone-safety"

def article_page(slug, eyebrow, title, lead, description, body, related):
    rel = guide_links(related)
    pages[slug] = (title, description, f'''
{pagehero(eyebrow, title, lead, '<p class="crumb"><a href="knowledge.html">Knowledge Hub</a></p>')}
<section class="section article-section"><div class="wrap article-layout">
<article class="article-body">
{body}
</article>
<aside class="article-side reveal"><h2>More guides</h2>{rel}<p><a class="textlink" href="knowledge.html">Back to the Knowledge Hub<span aria-hidden="true">→</span></a></p></aside>
</div></section>
{cta()}
''')

CANADA_RULES = f'''<h2>Rules in Canada</h2>
<p>Drone operations in Canada fall under Part IX of the Canadian Aviation Regulations, administered by Transport Canada. An aircraft with a total weight over 150 kg needs a Transport Canada Special Flight Operations Certificate (SFOC). Plan each site so the flight stays within the certificate and the conditions that apply to it.</p>
<p><a class="textlink" href="{TC_SPECIAL}">Transport Canada: Get permission for special drone operations<span aria-hidden="true">→</span></a></p>'''

article_page(
"knowledge-flight-safety.html",
"Knowledge Hub / Safety",
"Flight safety and return-to-home",
"Set up return-to-home for the site you are on today, and keep people clear of the propellers and the load.",
f"Return-to-home checks at a new work site, propeller and takeoff safety, and pre-flight and post-flight checklists for the {P}.",
f'''
<p class="lead">Return-to-home is only as safe as the settings behind it. A return altitude that cleared every obstacle at the last site can be too low for the wires, slopes, or cranes at the next one.</p>

<h2>Reset return-to-home at every new site</h2>
<p>Before hoisting starts at a new work site, review the return altitude and the action the aircraft takes if the control link is lost. Do not assume the values from the previous site still fit.</p>
<p>If the link drops and those settings are out of date, two things can happen. The aircraft may hold its position until the battery runs down and then descend. Or it may fly back at the old return altitude and meet a power line, rising ground, or a tower crane on the way.</p>
<p>A short test flight at the new site is the practical check. Confirm the return altitude clears the highest obstacle on the route home, and confirm what the aircraft will do if the signal is lost, before any load is lifted.</p>

<h2>Propellers and the takeoff position</h2>
<p>Treat the propellers as dangerous until they have completely stopped, including when the aircraft is sitting on the ground or holding a steady hover. Blades on a heavy-lift aircraft can cause severe injury.</p>
<p>At takeoff, stand behind the aircraft and face its tail. The stick directions match that viewpoint. From the front or the side, left and right can feel reversed, which raises the chance of flying toward the crew.</p>
<p>Keep ground crew at least 10 m back from the unloading point. If swing damping does not hold the load steady, a swinging heavy load carries a great deal of force.</p>

<h2>Pre-flight checklist</h2>
<ul class="check-list">
<li>Review the return altitude and lost-link behaviour for this site, and test them before hoisting.</li>
<li>Clear straps, tape, and other loose material from the takeoff area so the rotors cannot draw it in.</li>
<li>Inspect the propellers for damage.</li>
<li>Check that the takeoff and landing area is open enough for the aircraft.</li>
<li>Confirm the pilot will stand behind the aircraft, and that ground crew know to stay at least 10 m from the unloading point.</li>
<li>Check the battery charge and the weather before committing to the flight.</li>
</ul>

<h2>Post-flight checklist</h2>
<ul class="check-list">
<li>Wait until the propellers have fully stopped before anyone approaches.</li>
<li>Look over the propellers, arms, hook, and rope for damage from the flight.</li>
<li>Note any drift, warning, or unusual behaviour so it can be checked before the next flight.</li>
<li>Remove the batteries if the aircraft will sit unused, and store them as described in the battery guide.</li>
</ul>

{CANADA_RULES}
<p class="related-line">Related: <a href="knowledge-attitude-mode.html">GPS loss and attitude mode</a>, <a href="knowledge-batteries.html">Batteries</a>.</p>
''',
[("knowledge-calibration.html","Flight controller calibration"),("knowledge-attitude-mode.html","GPS loss and attitude mode"),("knowledge-batteries.html","Batteries"),("knowledge.html","Knowledge Hub")]
)

article_page(
"knowledge-calibration.html",
"Knowledge Hub / Maintenance",
"Flight controller calibration",
"Calibration tells the flight controller what level really is. Skipping it can leave the aircraft drifting.",
f"When to calibrate the {P} flight controller, and how to set up the calibration.",
f'''
<p class="lead">The flight controller uses calibration to learn the aircraft's true level attitude. Flying without it is a bit like weighing on a scale that was never zeroed: the aircraft can drift, and its attitude can be unstable.</p>

<h2>When to calibrate</h2>
<ul class="check-list">
<li>Before the first flight of a new aircraft that is still on its factory settings.</li>
<li>After a part is replaced, such as a motor or a propeller, or after a lifting payload is added, because the centre of gravity changes.</li>
<li>When you take over an aircraft someone else has been flying, even if they report no problems.</li>
<li>When the aircraft keeps drifting to one side in a hover and trim does not correct it.</li>
<li>After a hard impact, even if nothing looks damaged.</li>
</ul>

<h2>How to set it up</h2>
<p>Calibrate on flat, level ground, away from metal that could interfere. Follow the steps in the manual exactly rather than improvising. The process takes a few minutes.</p>
<p>If drift continues after calibration, stop and have the aircraft checked before flying with a load.</p>
<p class="related-line">Related: <a href="knowledge-flight-safety.html">Flight safety and return-to-home</a>, <a href="support.html#repairs">Repairs and service</a>.</p>
''',
[("knowledge-imu-troubleshooting.html","Shaking or drifting after IMU calibration"),("knowledge-flight-safety.html","Flight safety and return-to-home"),("knowledge-sling-scale.html","Taring the sling scale"),("knowledge.html","Knowledge Hub")]
)

article_page(
"knowledge-weather.html",
"Knowledge Hub / Operations",
"Weather and flying in rain",
"If rain makes the aircraft stop and hover, leave the protections on and do not force the flight.",
f"What a protective hover in rain means, how to respond, and cold-weather battery care for {P} operations.",
f'''
<p class="lead">Rain and mist can be mistaken for obstacles. The aircraft may brake and hold a hover. That response means the conditions are outside what the sensors can handle safely, not that the aircraft has failed.</p>

<h2>Keep obstacle avoidance on</h2>
<p>Do not switch off the obstacle-avoidance system to push through rain, and do not brake hard and force a turn. Rain reduces what radar and cameras can see, positioning can drift, and a single power line can be enough to cause a crash.</p>

<h2>If the aircraft stops in rain</h2>
<ol class="step-list">
<li>Keep the sticks steady. Decide whether the stop is rain interference or a real fault, and watch the rain, the signal, and the battery.</li>
<li>Do not force the flight. From an open, safe position, wait for the rain to ease, or return home carefully.</li>
<li>If you have to intervene, leave the protections on. Confirm there are no obstacles and that you have a clear line of sight, make only small, slow inputs as the manufacturer advises, and keep enough battery and room to retreat.</li>
</ol>
<p>Unless the job is urgent, do not fly in rain. The aircraft and the people below it are not worth the risk of rushing.</p>

<h2>Cold weather and batteries</h2>
<p>Cold reduces how well a lithium battery can deliver power. As general good practice, keep batteries out of the cold until they are needed, and let a cold pack warm up before charging rather than charging it straight from the cold. Do not charge a pack that is hot from a flight until it has cooled. Store batteries indoors, in a dry place, and not in a vehicle.</p>
{SERIES_NOTE}
<p>Field experience with the KF-150 series gives these charging limits: charge only between 5 °C and 40 °C, and in winter let a cold pack warm above 5 °C before charging. A pack that is too cold or too hot can show a temperature warning on its indicator lights.</p>
<p class="related-line">Related: <a href="knowledge-batteries.html">Batteries</a>, <a href="knowledge-video-link.html">Video link range</a>.</p>
''',
[("knowledge-batteries.html","Batteries"),("knowledge-video-link.html","Video link range"),("knowledge.html","Knowledge Hub")]
)

article_page(
"knowledge-video-link.html",
"Knowledge Hub / Operations",
"Video link range",
"A rated range assumes ideal conditions. Trees, hills, and interference can shorten the video link a great deal.",
f"Why the video link on a heavy-lift drone can drop well short of its rated range, and how to plan for that.",
f'''
<p class="lead">A lagging or lost video picture does not necessarily mean the aircraft is faulty. The link depends on distance, on what lies between the controller and the aircraft, and on radio interference.</p>

<h2>Why the link falls short</h2>
<p>A rated range, such as 2 km, is a figure for ideal conditions. In the field, the picture can lag, break up, or drop, and return-to-home can start, at only a few hundred metres.</p>
<ul class="check-list">
<li><strong>Distance.</strong> The signal weakens as the aircraft flies farther away. Field experience with the KF-150 series notes that one tree canopy costs a few dB, and dense forest can cost 30 dB or more, which can cut the effective range to about one thirtieth.</li>
<li><strong>Obstructions.</strong> Buildings, forest, and hillsides block the path between the aircraft and the controller. This is common on mountain sites and in valleys, where the aircraft can look fine while the signal is already blocked.</li>
<li><strong>Interference.</strong> Nearby radio sources make the picture lag and jump, and they increase delay.</li>
<li><strong>The site itself.</strong> Terrain and surroundings combine these effects, so the usable range changes from one site to the next.</li>
</ul>

<h2>Planning the link</h2>
<ul class="check-list">
<li>Walk or review the route before flying. Keep a clear line of sight, and avoid flying behind forest, buildings, or hills.</li>
<li>Fly high enough to stay above surrounding obstacles where the site allows it.</li>
<li>Stay away from cell towers, large buildings with heavy Wi-Fi use, and other drones.</li>
<li>In complex terrain, do not fly out to the maximum range.</li>
<li>Watch the signal strength on the controller. If it drops, adjust the antenna angle and how you hold the controller.</li>
<li>If the signal falls sharply, climb and change heading first. If it does not recover, return home.</li>
<li>At a new site, start with a short-range test and extend the distance gradually.</li>
</ul>
{SERIES_NOTE}
<p class="related-line">Related: <a href="knowledge-flight-safety.html">Flight safety and return-to-home</a>, <a href="knowledge-weather.html">Weather and flying in rain</a>.</p>
''',
[("knowledge-flight-safety.html","Flight safety and return-to-home"),("knowledge-rtk-gps.html","RTK and GPS"),("knowledge.html","Knowledge Hub")]
)

article_page(
"knowledge-rtk-gps.html",
"Knowledge Hub / Lift planning",
"RTK and GPS for sling work",
"Ordinary GPS is approximate. RTK gives the tighter position that placing a slung load needs, but it does not replace site planning.",
f"How ordinary GPS and RTK differ for sling loads, and what RTK does not handle on the {P}.",
f'''
<p class="lead">GPS gives a rough position. RTK is used when the load has to arrive at a specific point.</p>

<h2>What ordinary GPS can and cannot do</h2>
<p>With a good signal, ordinary GPS can be off by a few metres. Buildings, and reflections in valleys, can make the error larger. That is acceptable for general flying, but a few metres matters when a slung load of rebar, cement, gravel, equipment, or supplies has to be set down in a tight spot.</p>
<p>That error can put the load into a wall, a tree, a power line, or the wrong place. The risk is higher in valleys, in gusty wind, and when the load is swinging.</p>

<h2>What RTK adds</h2>
<p>RTK uses a ground base station at a precisely known point to send corrections in real time, which supports centimetre-level positioning. Routes can be steadier, the hover more precise, and the drop point easier to control on a platform, a hopper, or a marked spot.</p>
<p>The {P} supports RTK high-precision positioning for planned routes.</p>

<h2>What RTK does not do</h2>
<p>RTK does not avoid obstacles by itself, and it does not judge wind, payload, centre of gravity, rope swing, or hazards on the site. A successful lift still depends on matching the aircraft to the load, the pilot's experience, direction from the ground crew, the weather, and a survey of the site.</p>
<p>Ordinary GPS is enough for simple flying. Construction transfers, moving material in the mountains, and emergency supply work need careful positioning, planned routes, controlled drop points, and backup plans.</p>
<p class="related-line">Related: <a href="knowledge-attitude-mode.html">GPS loss and attitude mode</a>, <a href="knowledge-sling-scale.html">Taring the sling scale</a>.</p>
''',
[("knowledge-attitude-mode.html","GPS loss and attitude mode"),("knowledge-sling-scale.html","Taring the sling scale"),("knowledge.html","Knowledge Hub")]
)

article_page(
"knowledge-attitude-mode.html",
"Knowledge Hub / Safety",
"GPS loss and attitude mode",
"If the aircraft loses GPS and drops into attitude mode, steady it gently, climb into clear air, and do not use one-button return-to-home.",
f"How to recognise attitude mode after GPS is lost, and the steps to land safely.",
f'''
<p class="lead">In attitude mode, GPS and visual positioning are no longer available. The aircraft still holds its height and stays level, but it cannot hold its position, so wind and momentum make it drift.</p>

<h2>What changes in attitude mode</h2>
<p>Obstacle avoidance, one-button return-to-home, and follow modes stop working. Rough stick inputs can send the aircraft farther off course. On a heavy aircraft carrying a load, losing control is costly.</p>
<p>GPS is often lost near tall buildings, canyons, bridges, large trees, elevated structures, or power lines, where the signal is blocked or disturbed.</p>

<h2>Four steps</h2>
<ol class="step-list">
<li>Stay calm and do not slam the sticks. Use gentle opposite input to stop the drift and steady the aircraft.</li>
<li>Climb slowly into clear air and move away from lines, trees, and buildings. GPS may return.</li>
<li>Do not press one-button return-to-home. It does not work in attitude mode, and extra inputs can make the aircraft fly farther away.</li>
<li>If GPS does not return, do not continue into a complex area. Keep the nose pointing forward, choose an open, clear spot, and land slowly by hand.</li>
</ol>
<p>Practise the sequence before it is needed: stabilize, climb, do not use return-to-home, and land in the open.</p>
<p class="related-line">Related: <a href="knowledge-rtk-gps.html">RTK and GPS for sling work</a>, <a href="knowledge-flight-safety.html">Flight safety and return-to-home</a>.</p>
''',
[("knowledge-rtk-gps.html","RTK and GPS"),("knowledge-flight-safety.html","Flight safety and return-to-home"),("knowledge.html","Knowledge Hub")]
)

article_page(
"knowledge-batteries.html",
"Knowledge Hub / Maintenance",
"Batteries: storage, indicator lights, and low charge",
"Most storage damage comes from leaving a pack too empty. Read the indicator lights before deciding a pack has failed, and turn back before the charge is low.",
f"Battery storage, an English table of indicator-light patterns, and low-battery thresholds for KF-150 series field practice, with a note to check the {P} manual.",
f'''
<p class="lead">Heavy-lift batteries are often damaged in storage rather than in flight. A pack left nearly empty can fall into a locked state, and a deeply discharged pack can be permanently damaged.</p>
{SERIES_NOTE}

<h2>Storage</h2>
<p>Lithium batteries slowly lose charge even when switched off. Field experience with the KF-150 series puts that self-discharge at about 2–5% a month. If a pack is stored below about 10%, the cells can fall to 2.5 V or lower within months. The battery management system may then lock the pack in sleep mode, so it will not turn on or charge.</p>
<p>At very low voltage, the cells can be damaged internally, which can lead to swelling, higher internal resistance, and permanent loss of capacity.</p>
<ul class="check-list">
<li>If a pack will be unused for more than 10 days, store it at 40–60% charge. About 60%, shown as 3 bars, is about 3.8–3.85 V per cell in this field experience.</li>
<li>Do not store a pack full, and do not store it empty.</li>
<li>Check stored packs every 1–2 months. If a pack is under 30%, top it up to 50–60%.</li>
<li>Every 3 months, do a full charge and discharge, then bring the pack down to about 65% before storing it again.</li>
<li>Store packs at 15–25 °C in a dry, ventilated place, away from sun and heat.</li>
<li>Do not leave packs in a vehicle. A closed vehicle in summer can exceed 60 °C.</li>
<li>For long storage, take the batteries out of the aircraft so standby drain does not empty them.</li>
</ul>

<h2>If a pack will not charge</h2>
<p>Do not force a pack that will not charge. A mild sleep state, where the voltage is still in a safe range and there is no swelling, leakage, or damage, may recover with a normal recharge.</p>
<p>Severe starvation is different: cells under 1.5 V, swelling, or a voltage difference between cells of more than 1 V. That is hardware damage. Do not force it, because of the fire risk. Leave recovery to qualified service people, and do not open the pack.</p>

<h2>Charging</h2>
<ul class="check-list">
<li>Use the original charger. A third-party charger can communicate poorly with the battery management system and increase imbalance between cells.</li>
<li>Charge only between 5 °C and 40 °C.</li>
<li>In winter, let a cold pack warm above 5 °C before charging. Field experience suggests allowing 20–30 minutes.</li>
<li>In summer, let a pack cool after it has been in the sun.</li>
<li>Do not leave heavy-lift packs charging unattended overnight.</li>
</ul>
<p>In cold weather, keep packs warm until use, and do not charge a pack that is still cold or still hot from flight. See <a href="knowledge-weather.html">Weather and flying in rain</a>.</p>

<h2>Indicator lights</h2>
<p>The four indicator lights show charging and faults. A flashing pack is not necessarily worn out. Light 1 is the light next to the power button, and lights 2, 3, and 4 continue to the left. Note which light is flashing and whether it flashes 2 or 3 times per second.</p>
<div class="table-wrap"><table class="light-table">
<thead><tr><th>Light pattern</th><th>Meaning</th><th>What to do</th></tr></thead>
<tbody>
<tr><td>Lights running one after another</td><td>Normal charging. A faster sequence means faster charging.</td><td>No action needed.</td></tr>
<tr><td>One light flashing on its own</td><td>Battery protection has tripped.</td><td>Use the position and flash rate in the rows below.</td></tr>
<tr><td>Light 2, 2 flashes per second</td><td>Charging current too high.</td><td>Try a compatible charger and power cable first.</td></tr>
<tr><td>Light 2, 3 flashes per second</td><td>Charging short circuit or internal communication fault.</td><td>If it still flashes 3 times per second, send the pack for service.</td></tr>
<tr><td>Light 3, 2 flashes per second</td><td>Overcharge, or pack voltage high.</td><td>Put the pack in the aircraft, power on, and discharge to one bar, then recharge.</td></tr>
<tr><td>Light 3, 3 flashes per second</td><td>Charger output voltage too high.</td><td>Put the pack in the aircraft, power on, and discharge to one bar, then recharge.</td></tr>
<tr><td>Light 4, 2 flashes per second</td><td>Too cold.</td><td>In winter, warm the pack before charging.</td></tr>
<tr><td>Light 4, 3 flashes per second</td><td>Too hot.</td><td>Do not charge a hot pack straight after landing. Let it rest 10–20 minutes.</td></tr>
<tr><td>All 4 lights flashing fast</td><td>Pack is damaged.</td><td>Send it for service. Do not try to repair it yourself.</td></tr>
<tr><td>Lights 2 and 3 solid</td><td>Firmware update failed.</td><td>Charge above 75% and try the update again.</td></tr>
<tr><td>Lights 3 and 4 flash 3 times, turn off, and repeat</td><td>Communication fault.</td><td>Reseat the connector. If it continues, send the pack for service.</td></tr>
</tbody>
</table></div>
<p>Do not force-charge a faulty pack, and do not fly with one.</p>

<h2>Low battery in flight</h2>
<p>Start each flight with full batteries, estimate the distance, and keep enough charge for the trip out and back.</p>
<ul class="check-list">
<li>At 30%, prepare to return.</li>
<li>At 20%, return immediately. Do not continue the task.</li>
<li>Below 5%, the aircraft starts a forced landing wherever it is, which may be a road, a crowd, forest, or water.</li>
</ul>
<p>Plan the return while there is still a margin. Running a pack down to a forced landing risks the aircraft and anyone below it. A single deep over-discharge can also ruin a pack.</p>
<p class="related-line">Related: <a href="knowledge-weather.html">Weather and flying in rain</a>, <a href="support.html#parts">Parts</a>.</p>
''',
[("knowledge-weather.html","Weather and flying in rain"),("knowledge-calibration.html","Flight controller calibration"),("knowledge.html","Knowledge Hub")]
)

article_page(
"knowledge-sling-scale.html",
"Knowledge Hub / Lift planning",
"Taring the sling scale",
"If weighed loads and trip counts do not match the records, the cause is often the tare, not the scale.",
f"Ground tare, rigging tare, and the empty airborne check for the sling weighing system.",
f'''
<p class="lead">The rope, hook, and basket all weigh something. If the empty reading is not zero, that extra weight is added to every trip and the totals drift away from the records.</p>

<h2>Ground tare first</h2>
<p>Set the aircraft level on the ground. Let the rope hang freely and straight down, with nothing pressing on it and nothing attached. Then tare the scale. The reading must be zero.</p>

<h2>Rigging tare as the backup</h2>
<p>Before takeoff, the empty basket and rigging weight can be entered manually, or one empty hover can be used so the aircraft learns that weight. The rigging weight is then removed from the load reading.</p>

<h2>Check again once airborne</h2>
<p>After a ground tare, look at the empty reading again when the aircraft is airborne. If it is not zero, tare again before starting work.</p>
<p>The working order is: ground tare first, rigging tare as the backup, confirm a zero reading with nothing on the hook, then start work. Weights and trip counts then have a better chance of matching the records.</p>
<p class="related-line">Related: <a href="knowledge-rtk-gps.html">RTK and GPS for sling work</a>, <a href="knowledge-calibration.html">Flight controller calibration</a>.</p>
''',
[("knowledge-rtk-gps.html","RTK and GPS"),("knowledge-calibration.html","Flight controller calibration"),("knowledge.html","Knowledge Hub")]
)

article_page(
"knowledge-insurance.html",
"Knowledge Hub / Ownership",
"Insurance and crash claims",
"Liability cover and hull cover are separate. Read the policy before a loss, and preserve evidence after one.",
"Third-party liability and hull insurance, policy terms to check, and what to keep after a crash.",
f'''
<p class="lead">Buying insurance does not mean every crash is paid. The type of cover, the policy terms, and what happens after the accident all affect a claim.</p>

<h2>Two kinds of cover</h2>
<p>Third-party liability insurance covers injury to people and damage to vehicles and property. Hull insurance covers the aircraft and its equipment, such as a camera or payload. They are bought separately, so one does not replace the other.</p>

<h2>What to check in the policy</h2>
<ul class="check-list">
<li>The coverage limits.</li>
<li>The deductible.</li>
<li>Whether repairs must be done by the manufacturer or an approved shop.</li>
<li>Whether uncertified third-party accessories or modifications can void a claim. In one reported case, an aircraft crashed with a large value of added equipment, including a thermal camera, a spotlight, and an adapter board, and the claim was denied.</li>
</ul>

<h2>After a crash</h2>
<ul class="check-list">
<li>Save the flight logs, and take photos and video of the scene.</li>
<li>Report the loss to the insurer promptly.</li>
<li>Do not dismantle or repair the aircraft before the insurer has assessed it.</li>
</ul>
<p>This is general information, not insurance advice. Ask the insurer what the policy requires.</p>
<p class="related-line">Related: <a href="support.html#warranty">Warranty</a>, <a href="knowledge.html">Knowledge Hub</a>.</p>
''',
[("knowledge-flight-safety.html","Flight safety and return-to-home"),("knowledge.html","Knowledge Hub")]
)

article_page(
"knowledge-rope-drops.html",
"Knowledge Hub / Operations",
"Emergency rope and equipment drops",
"Dropping a rope or equipment to a crew is not the same as ordinary sling work. It is not a way to carry a person.",
"Using a heavy-lift drone to drop rope or equipment to people on the ground, and why carrying a person is not permitted in Canada.",
f'''
<p class="lead">An emergency drop of rope or equipment leaves much less room for error than a normal sling delivery. Plan it as its own task, with the crew briefed and the drop point clear.</p>

<h2>Rope or equipment only</h2>
<p>Carrying a person on a drone is not permitted in Canada. Do not use the aircraft to lift, lower, or carry anyone. A drop is limited to rope or equipment delivered to people who are already on the ground.</p>

<h2>Planning the drop</h2>
<ul class="check-list">
<li>Choose a drop point that is clear of people, power lines, and structures, and keep the crew away from it until the item is released and the aircraft has moved off.</li>
<li>Use a rope or equipment setup intended for the aircraft, and follow the manual for attaching and releasing it.</li>
<li>Check the return-to-home settings, the battery, the weather, and the video link before the flight, as for any other lift.</li>
<li>Keep ground crew at least 10 m from the unloading point.</li>
</ul>

{CANADA_RULES}
<p class="related-line">Related: <a href="knowledge-flight-safety.html">Flight safety and return-to-home</a>, <a href="industries.html#wildfire">Wildfire support</a>.</p>
''',
[("knowledge-flight-safety.html","Flight safety and return-to-home"),("knowledge.html","Knowledge Hub")]
)

article_page(
"knowledge-imu-troubleshooting.html",
"Knowledge Hub / Maintenance",
"Shaking or drifting after IMU calibration",
"A calibration marked as successful does not rule out a mechanical, sensor, power, or positioning problem.",
"A calibration marked as successful does not rule out a mechanical, sensor, power, or positioning problem.",
f'''
<p class="lead">The inertial measurement unit (IMU) combines a gyroscope and an accelerometer to measure the aircraft's attitude. It sends that data to the flight controller. Positioning relies mainly on GPS, so a stable hover depends on more than the IMU alone.</p>
<p>After power-up, the aircraft needs time to warm up and complete its self-check. If the static offset is beyond the limit for that aircraft model, the app will prompt for calibration. Calibration stores a new zero reference while the aircraft is stationary and level. It corrects an existing static offset. It cannot repair damaged hardware or correct a problem in the airframe, and repeating it without finding the cause wastes time and adds risk to the next lift.</p>
<h2>Check the airframe and propellers first</h2>
<p>With the aircraft powered off and the propellers completely stopped, inspect the frame, arms, motor mounts, and propellers. Look for bending, cracks, chips, loose parts, and other damage. Gently check each propeller as described in the manual. If it moves excessively or can be pulled loose, its mounting needs attention.</p>
<p>A chipped, cracked, or bent propeller can be out of balance and cause vibration. Replace visibly damaged parts promptly rather than carrying a load with them. A structural failure during a lift can cost far more than a replacement part. If the airframe itself is bent, the aircraft's physical reference is no longer correct, and it may still tilt or drift after calibration.</p>
<h2>Look at the IMU mounting and the IMU itself</h2>
<p>The IMU sits on vibration-damping mounts that keep motor and airframe vibration away from the sensor. If the damping material cracks, separates from its mounting, or becomes deformed, vibration reaches the sensor as soon as the motors run. The readings can jump, and the aircraft may drift or shake.</p>
<p>A fall or hard impact can damage the IMU, its solder joints, or the circuit board. Some of these faults do not appear during a stationary calibration and show up only when the aircraft vibrates. After an impact, or if vibration continues despite a sound airframe, have the aircraft checked before lifting a load.</p>
<h2>Consider power supply and temperature</h2>
<p>An unstable power supply can cause random jumps in IMU readings and occasional error messages.</p>
<p>Changes in temperature also affect these sensors. Poor heat dissipation, a rapid temperature change, or insufficient warm-up can shift the sensor's zero point and make an earlier calibration unreliable. Check the battery and power connections, and allow the aircraft to warm up as the manual describes.</p>
<h2>Rule out compass and GPS problems</h2>
<p>Drifting is not always caused by the IMU. Compass interference, a compass fault, loss of GPS signal, or abnormal data in the flight controller can produce similar symptoms. Check these systems separately.</p>
<h2>Calibrate in suitable conditions</h2>
<ul class="check-list">
<li>Choose a flat, firm surface with no vibration.</li>
<li>Avoid direct sunlight, high heat, and large changes in temperature.</li>
<li>Keep away from strong electronic or magnetic interference.</li>
<li>Wait until the aircraft has finished warming up, then follow the manual.</li>
</ul>
<p>A calibration performed in poor conditions can store an incorrect reference even when the app reports success. Another calibration in the same conditions can make the aircraft harder to fly.</p>
<h2>Recommended troubleshooting order</h2>
<ol class="step-list">
<li>Note whether the calibration itself failed or whether the problem appeared in flight after a successful calibration.</li>
<li>Inspect the mechanical structure, propellers, and IMU vibration damping.</li>
<li>Check the IMU and its power supply.</li>
<li>Check the compass, GPS, and other sensors for faults or interference.</li>
</ol>
<p>If the aircraft continues to shake, drift, or report errors, do not start a loaded flight. Have the problem corrected first. Before resuming work with a slung load, carry out a short unloaded hover check, with the safety zones around the aircraft and the flight area kept free of people.</p>
<h2>Rules in Canada</h2>
<p>Under the Canadian Aviation Regulations, no one may operate a drone recklessly or negligently in a way that endangers, or is likely to endanger, aviation safety or any person. Do not fly an aircraft that has a known fault affecting safe flight. Follow the manufacturer's instructions and maintain the aircraft as required. Drone operations in Canada fall under Part IX of the Canadian Aviation Regulations, and an aircraft with a total weight over 150 kg needs a Transport Canada Special Flight Operations Certificate (SFOC).</p>
<p><a class="textlink" href="{TC_SPECIAL}">Transport Canada: Get permission for special drone operations<span aria-hidden="true">→</span></a></p>
<p class="related-line">Related: <a href="knowledge-calibration.html">Flight controller calibration</a>, <a href="knowledge-attitude-mode.html">GPS loss and attitude mode</a>, <a href="knowledge-flight-safety.html">Flight safety and return-to-home</a>.</p>
''',
[('knowledge-calibration.html', 'Flight controller calibration'), ('knowledge-attitude-mode.html', 'GPS loss and attitude mode'), ('knowledge-flight-safety.html', 'Flight safety and return-to-home'), ('knowledge.html', 'Knowledge Hub')]
)

knowledge_items = [
("getting-started","Getting started",f"An introduction to the {P}, its transport system, and what to consider before using it.",link("kf-150pro.html",f"Explore the {P}") + guide_links([("knowledge-flight-safety.html","Flight safety and return-to-home"),("knowledge-calibration.html","Flight controller calibration")])),
("transport-canada","Transport Canada rules and the SFOC process","In Canada, flying an aircraft with a total weight over 150 kg requires a Transport Canada Special Flight Operations Certificate (SFOC). A Transport Canada SFOC-RPAS provides permission for medium or high-complexity special drone flight operations. A more detailed guide will be added here.",f'<a class="textlink" href="{TC_MEDIUM}">Transport Canada permission guidance →</a>'),
("lift-planning","Lift planning and safety","Plan the load, the site, the weather, and the people working nearby before a lift.",link("specs.html#altitude","View payload and altitude limits") + guide_links([("knowledge-flight-safety.html","Flight safety and return-to-home"),("knowledge-weather.html","Weather and flying in rain"),("knowledge-video-link.html","Video link range"),("knowledge-rtk-gps.html","RTK and GPS for sling work"),("knowledge-attitude-mode.html","GPS loss and attitude mode"),("knowledge-sling-scale.html","Taring the sling scale"),("knowledge-rope-drops.html","Emergency rope and equipment drops")])),
("maintenance","Maintenance and batteries","Calibration, battery storage, indicator lights, and low-charge limits.",link("support.html#repairs","Repairs &amp; service") + guide_links([("knowledge-calibration.html","Flight controller calibration"),("knowledge-imu-troubleshooting.html","Shaking or drifting after IMU calibration"),("knowledge-batteries.html","Batteries: storage, indicator lights, and low charge")])),
("firefighting","Firefighting use","Future articles will describe water bucket use for initial attack and hot-spot work, and carrying hose, pumps, and gear to fire crews. Contact us to discuss available equipment.",link("kf-150pro.html#firefighting","Firefighting support")),
("faqs","FAQs","Short answers to common questions about the aircraft, buying from "+B+" or a dealer, and getting support. More questions will be added here.",link("knowledge.html#faq-list","Read common questions") + guide_links([("knowledge-insurance.html","Insurance and crash claims")])),
("manuals","Manuals and downloads","Manuals and downloadable documents are not yet available on this site. Contact "+B+" or your dealer to request documentation for your aircraft.",link("contact.html?interest=technical","Request documentation"))
]
knowledge_cards = "".join(
 f'<article class="card knowledge-card reveal" id="{id}"><span class="card-num">0{i+1}</span><h2>{title}</h2><p>{summary}</p>{more}</article>'
 for i,(id,title,summary,more) in enumerate(knowledge_items)
)
pages["knowledge.html"] = ("Knowledge Hub",f"Guides and information about the {P}, flying in Canada, lift planning, maintenance, and firefighting use.",f'''
{pagehero("Knowledge Hub","Get to know the aircraft.",f"Information to help you understand the {P} and plan for its use. The Knowledge Hub is being built, and more detailed guides will be added.")}
<section class="section"><div class="wrap"><div class="grid g3">{knowledge_cards}</div></div></section>
<section class="section" style="padding-top:0"><div class="wrap">
{head("Canada","Check the current rules.","Transport Canada publishes the requirements and instructions for applying for permission for special drone operations.")}
<p><a class="textlink" href="{TC_SPECIAL}">Transport Canada: Get permission for special drone operations →</a></p>
<div class="mt">{SFOC}</div>
</div></section>
<section class="section" id="faq-list" style="padding-top:0"><div class="wrap">
{head("FAQs","Common questions.")}
<div class="grid g2">
<div class="card"><h3>Where can I buy the {P}?</h3><p>You can contact {B} directly or buy through an authorized Canadian dealer.</p></div>
<div class="card"><h3>Who can help with an SFOC application?</h3><p>Contact {B} or an authorized dealer to discuss assistance with an application. Transport Canada issues the certificate.</p></div>
<div class="card"><h3>Can the aircraft always carry its maximum payload?</h3><p>No. The safe operating payload decreases as altitude increases. See the specifications for the limits.</p>{link("specs.html#altitude","View specifications")}</div>
<div class="card"><h3>Where do I go for repairs?</h3><p>Contact {B} or your dealer to describe the issue.</p>{link("support.html#repairs","Repairs &amp; service")}</div>
</div></div></section>
{cta()}
''')


for lang in ("en", "zh"):
 for filename,(title,description,body) in pages.items():
        page_title = f"{title} | {CO}" if title else f"{CO} | {P} heavy-lift cargo drone"
        doc = f'''<!doctype html>
    <html lang="en-CA">
    <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <meta name="robots" content="noindex,nofollow">
    <meta name="theme-color" content="#08090b">
    <title>{page_title}</title>
    <meta name="description" content="{escape(description,quote=True)}">
    <link rel="icon" href="img/favicon.svg" type="image/svg+xml">
    <link rel="stylesheet" href="css/site.css">
    <script src="js/config.js" defer></script>
    <script src="js/site.js" defer></script>
    <noscript><style>.nav{{display:block;position:static}}.header{{position:relative}}.submenu[hidden]{{display:block!important}}.navwrap{{height:auto;flex-wrap:wrap;padding:12px 0}}.page-hero{{padding-top:50px}}</style></noscript>
    </head>
    <body>
    <a class="skip" href="#main">Skip to content</a>
    {nav(filename)}
    <main id="main">
    {body}
    </main>
    {FOOTER}
    </body>
    </html>
    '''
        ACTIVE = config_for(lang)
        if lang == "zh":
            doc = doc.replace('<html lang="en-CA">','<html lang="zh-Hans">',1)
        en_url = ("../" if lang == "zh" else "") + filename
        zh_url = ("" if lang == "zh" else "zh/") + filename
        alternates = (
         f'<link rel="alternate" hreflang="en" href="{en_url}">\n'
         f'<link rel="alternate" hreflang="zh-Hans" href="{zh_url}">\n'
         f'<link rel="alternate" hreflang="x-default" href="{en_url}">'
        )
        doc = doc.replace("</head>", alternates + "\n</head>",1)
        parser = ChineseRenderer() if lang == "zh" else Renderer()
        parser.feed(doc)
        parser.close()
        rendered = "".join(parser.out)

        remainder = re.sub(r'data-config-[a-z-]+="[^"]*"', "", rendered)
        if TOKEN.search(remainder):
            raise SystemExit(f"Unresolved config token in {filename}")
        if lang == "en":
            en_href, zh_href = filename, "zh/" + filename
        else:
            en_href, zh_href = "../" + filename, filename
        en_current = ' aria-current="true"' if lang == "en" else ""
        zh_current = ' aria-current="true"' if lang == "zh" else ""
        switch_label = "切换语言" if lang == "zh" else "Change language"
        switch = (
            f'<div class="lang-switch" role="group" aria-label="{switch_label}">'
            f'<a href="{en_href}" lang="en" hreflang="en" data-lang-switch{en_current}>EN</a>'
            f'<span aria-hidden="true">/</span>'
            f'<a href="{zh_href}" lang="zh-Hans" hreflang="zh-Hans" data-lang-switch{zh_current}>中文</a>'
            f'</div>'
        )
        rendered = rendered.replace('<span class="lang-slot"></span>', switch, 1)
        visible = re.sub(r'data-config-[a-z-]+="[^"]*"', "", rendered)
        if re.search(r"\{\{?[A-Z][A-Z0-9_]*\}?\}", visible):
            raise SystemExit(f"Literal placeholder in {lang}/{filename}")
        # Sentence-ending period after a configurable name: keep it in its own
        # span so it can hide when the name already ends with "." (site.js redoes this on load).
        def _eos(m):
            hide = ' hidden' if m.group(2).endswith('.') else ''
            return f'{m.group(1)}<span class="eos"{hide}>.</span>'
        rendered = re.sub(r'(<span data-config="[A-Z_]+">([^<]*)</span>)\.(?=[\s<])', _eos, rendered)
        rendered = re.sub(r'((?:content|title|aria-label|alt)="[^"]*?[^.])\.\.(?!\.)', r'\1.', rendered)
        output = ROOT / filename if lang == "en" else ROOT / "zh" / filename
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(rendered, encoding="utf-8")
        print("Wrote", output.relative_to(ROOT))

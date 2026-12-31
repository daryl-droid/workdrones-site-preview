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
        cur = ' aria-current="page"' if current == h else ""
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

knowledge_items = [
("getting-started","Getting started",f"An introduction to the {P}, its transport system, and what to consider before using it. Full guides will be added here.",link("kf-150pro.html",f"Explore the {P}")),
("transport-canada","Transport Canada rules and the SFOC process","In Canada, flying an aircraft with a total weight over 150 kg requires a Transport Canada Special Flight Operations Certificate (SFOC). A Transport Canada SFOC-RPAS provides permission for medium or high-complexity special drone flight operations. A more detailed guide will be added here.",f'<a class="textlink" href="{TC_MEDIUM}">Transport Canada permission guidance →</a>'),
("lift-planning","Lift planning and safety","Future guides will cover load weight, altitude, terrain, weather, and work-area safety. Detailed lift planning guidance will be added here.",link("specs.html#altitude","View payload and altitude limits")),
("maintenance","Maintenance and batteries","This category will cover inspecting the aircraft, maintenance, and charging and storing batteries. These guides will be added here.",link("support.html#repairs","Repairs &amp; service")),
("firefighting","Firefighting use","Future articles will describe water bucket use for initial attack and hot-spot work, and carrying hose, pumps, and gear to fire crews. Contact us to discuss available equipment.",link("kf-150pro.html#firefighting","Firefighting support")),
("faqs","FAQs","Short answers to common questions about the aircraft, buying from "+B+" or a dealer, and getting support. More questions will be added here.",link("knowledge.html#faq-list","Read common questions")),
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

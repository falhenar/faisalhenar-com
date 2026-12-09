# -*- coding: utf-8 -*-
"""Write the static pages of the photography room, which is /photography/.

The room is two walls of prints and, behind them, the contact sheets each
print was circled on, and a page for every photograph. Everything is laid
out here, at build time, so the pages work with JavaScript off and look the
same on every build: circles, handwriting wobble and the positions on the
boards all come from seeded randomness keyed on the photograph's id.

Reads (never writes):
  photography/data/photos.json       the master collection: src, w, h, alt
  photography/data/sheets.json       contact sheets, newest first, and the
                                     addresses retired from the room
  photography/data/walls.json        the two walls, in hanging order
  photography/data/photo-meta.json   tone, place, local capture time, and
                                     an "alt" that overrides photos.json
                                     until the same edit reaches it

Writes (see BUILD):
  photography/index.html                    the wall
  photography/sheets/index.html             every contact sheet
  photography/sheets/<sheet-id>/index.html  one per sheet
  photography/p/<photo-id>/index.html       one per photograph
  photography/everything/index.html         every photograph, newest first
  redirect pages at the older addresses: photography/index/ (the old Index)
  and everything under photography/room/ (where the room was previewed)
  sitemap.xml, between its BUILD:photography markers: every page above
  that is not a redirect, except the photograph pages. Those are public and
  linked from their contact sheet, but are deliberately left out of the
  sitemap so it lists only the pages we ask search engines to read first.

A "between walks" sheet (kind "between") holds the single photographs of
one month that belong to no walk; each frame shows its own place, as on the
old "loose" sheet it replaced.

Retired addresses (sheets.json "retired") are pages that once existed and
must keep working: a removed sheet's address forwards to the contact
sheets, a removed photograph's page to the sheet it was on (or to the
contact sheets, if that sheet is gone too). An id in "retired" is never
given to another photograph or sheet.

photography/room-assets/room.css and room.js are written by hand, not by
this tool.
No page carries an inline script: the live Content-Security-Policy runs
scripts from files on the site only. What room.js's viewer needs travels in
data- attributes on the links.

Before writing anything the build checks the data, then every generated
page (one h1, a title, a canonical link, no noindex; a redirect page is
noindex and refreshes to its new address), then every page in the site:
each internal link on a generated page, and each link anywhere that points
into /photography/, must resolve to a page, an id on it, or a file.

Not touched, and still used by the Website Manager until it is updated:
photos.json, exhibition.json, photography/photos/, and the old Exhibition
and Index scripts in photography/js/.

Run from the repository root:  python3 tools/build-photography.py
"""
import hashlib, html, json, math, os, random, re, unicodedata
from urllib.parse import urljoin, urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ORIGIN = "https://faisalhenar.com"
DATA = os.path.join(ROOT, "photography", "data")
ROOM_URL = "/photography/"
SHEETS_URL = ROOM_URL + "sheets/"
# Where FH lives. Sheets from here get no trip divider on the contact sheets; every other country does.
HOME_COUNTRY = "Suriname"
EVERYTHING_URL = ROOM_URL + "everything/"
ASSETS_URL = ROOM_URL + "room-assets/"
PREVIEW_URL = ROOM_URL + "room/"          # where the room was previewed
OLD_INDEX_URL = ROOM_URL + "index/"       # the Index before the room
VERSION_SOURCE = "note.html"              # a hand-written page carrying base.css and menu.js versions

# What gets built.
BUILD = ["wall", "sheets-index", "sheets", "photographs", "everything", "redirects"]

ROOM_CSS_VERSION = "10"
ROOM_JS_VERSION = "9"

MAX_CIRCLED = 4
MAX_WALL = 12
WALL_SEEDS = {"bw": 1, "colour": 4}
WALL_NAMES = {"bw": "Black and white", "colour": "Colour"}
WALL_LABELS = {"bw": "black and white", "colour": "colour"}
MARK_WORDS = {"bw": "b/w", "colour": "colour"}
FASTENERS = ["pin-red", "pin-blue", "pin-yellow", "two-pins", "clip", "tape-corners", "tape-top"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]
IMAGE_WIDTHS = (400, 800, 1200)
EVERYTHING_WIDTHS = (300, 600)
ROW_HEIGHT = {"computer": 130, "phone": 72}
PAGE_WIDTHS = (800, 1200, 2000)
OG_WIDTH = 1200
BOARD_WIDTH = 1312
BOARD_HEAD = 270          # board pixels above the first row: the wall's name and, on black and white, the index card
TABLE_FRAMES = 8          # frames drawn on the latest sheet on the work table


def place_slug(name):
    """The address form of a country: Suriname -> suriname, Côte d'Ivoire -> cote-d-ivoire."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")


def read(path):
    with open(path, encoding="utf-8", newline="") as handle:
        return handle.read()


def write(path, text):
    # LF endings, enforced for the whole repository by .gitattributes.
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def load(name):
    return json.loads(read(os.path.join(DATA, name)))


def esc(value):
    return html.escape(value, quote=True)


# ---------- seeded drawing: circles, handwriting, boards ----------

def seed_of(s):
    """A stable number from an id."""
    return int(hashlib.md5(s.encode()).hexdigest()[:8], 16)


def loop_path(seed, passes=1, overshoot=0.3, wob=0.035, cx=50, cy=40, rx=47, ry=36):
    r = random.Random(seed)
    tilt = math.radians(r.uniform(-7, 7)); t0 = r.uniform(0, 2 * math.pi)
    a = [r.uniform(-wob, wob) for _ in range(3)]; p = [r.uniform(0, 6.3) for _ in range(3)]
    span = 2 * math.pi * passes + overshoot; n = int(70 * passes) + 12; pts = []
    for k in range(n + 1):
        t = t0 + span * k / n
        g = 1 + a[0] * math.sin(2 * t + p[0]) + a[1] * math.sin(3 * t + p[1]) + a[2] * math.sin(5 * t + p[2])
        g *= 1 + 0.045 * (k / n)
        x = rx * g * math.cos(t); y = ry * g * math.sin(t)
        X = cx + x * math.cos(tilt) - y * math.sin(tilt); Y = cy + x * math.sin(tilt) + y * math.cos(tilt)
        pts.append(f"{X:.2f} {Y:.2f}")
    return "M" + " L".join(pts)


def jitter_spans(text, seed):
    """Handwriting wobble: one inline-block span per letter."""
    r = random.Random(seed); words = []
    for word in text.split(" "):
        letters = "".join(f'<span style="display:inline-block;transform:rotate({r.uniform(-6,6):.1f}deg) translateY({r.uniform(-1.6,1.6):.1f}px)">{esc(ch)}</span>' for ch in word)
        # a word never breaks between its letters
        words.append(f'<span style="white-space:nowrap">{letters}</span>' if len(word) > 1 else letters)
    return " ".join(words)


def board_layout(items, seed, portrait, cw=305, top=60):
    """items: ids in wall order; portrait: ids taller than wide. Returns (positions, board_height)."""
    r = random.Random(seed); pos = []; y = top; rowh = 0
    for n, i in enumerate(items):
        c = n % 4
        if c == 0 and n: y += rowh + 80; rowh = 0
        w = r.randint(190, 215) if i in portrait else r.randint(262, 296)
        h = (w - 16) * (4 / 3 if i in portrait else 0.75) + 16
        x = 40 + c * cw + (cw - w) // 2 + r.randint(-18, 18) - 20
        yy = y + r.randint(0, 26); rowh = max(rowh, h + 26)
        pos.append({"id": i, "x": x, "y": round(yy), "w": w, "rot": round(r.uniform(-2.6, 2.6), 1)})
    return pos, int(y + rowh + 90)


def circle_svg(photo_id, extra_class=""):
    d = loop_path(seed_of(photo_id))
    return (f'<svg class="circle{extra_class}" viewBox="0 0 100 80" preserveAspectRatio="none" aria-hidden="true" focusable="false">'
            f'<path d="{d}" pathLength="100" stroke-width="1.25" opacity="0.92"/>'
            f'<path d="{d}" pathLength="100" stroke-width="0.5" opacity="0.45" transform="translate(0.6 0.5)"/>'
            '</svg>')


# ---------- images: the same Cloudflare URLs as photography/js/image-url.js ----------

PHOTO_DELIVERY_VERSION = 1
_PHOTO_REVISIONS = {}


def content_revision(photo):
    src = photo["src"]
    if src not in _PHOTO_REVISIONS:
        path = os.path.realpath(os.path.join(ROOT, "photography", src))
        image_root = os.path.realpath(os.path.join(ROOT, "photography", "photos"))
        if os.path.commonpath([path, image_root]) != image_root:
            raise SystemExit("ERROR: unsafe photograph source for content revision.")
        with open(path, "rb") as image:
            _PHOTO_REVISIONS[src] = hashlib.file_digest(image, "sha256").hexdigest() if hasattr(hashlib, "file_digest") else hashlib.sha256(image.read()).hexdigest()
    return _PHOTO_REVISIONS[src]


def original(photo):
    return "/photography/" + photo["src"] + "?rev=" + content_revision(photo)


def cf_image(photo, width):
    return f"/cdn-cgi/image/width={width},fit=scale-down,format=auto/{original(photo).lstrip('/')}"


def revised_homepage(photos):
    path = os.path.join(ROOT, "index.html")
    markup = read(path)
    for photo in photos.values():
        pattern = r"(/(?:cdn-cgi/image/[^/\"\s]+/)?photography/" + re.escape(photo["src"]) + r")(?=[?\"\s])(?:\?rev=[0-9a-f]{64})?"
        if re.search(pattern, markup):
            revision = content_revision(photo)
            markup = re.sub(pattern, lambda match: match.group(1) + "?rev=" + revision, markup)
            def dimensions(match):
                tag = match.group(0)
                if "/photography/" + photo["src"] not in tag:
                    return tag
                tag = re.sub(r'\bwidth="[0-9]+"', lambda _: 'width="' + str(photo["w"]) + '"', tag)
                return re.sub(r'\bheight="[0-9]+"', lambda _: 'height="' + str(photo["h"]) + '"', tag)
            markup = re.sub(r"<img\b[^>]+>", dimensions, markup)
    return path, markup


def img_tag(photo, sizes, src_width=800, widths=IMAGE_WIDTHS, lazy=True):
    widths = [w for w in widths if w <= photo["w"]] or [photo["w"]]
    srcset = ", ".join(f"{cf_image(photo, w)} {w}w" for w in widths)
    loading = 'loading="lazy" decoding="async"' if lazy else 'fetchpriority="high" decoding="async"'
    return (f'<img src="{cf_image(photo, src_width)}" srcset="{srcset}" sizes="{sizes}" '
            f'data-orig="{original(photo)}" width="{photo["w"]}" height="{photo["h"]}" '
            f'alt="{esc(photo["alt"])}" {loading}>')


# Where the colophon says how the photographs may be used.
IMAGE_RIGHTS_URL = ORIGIN + "/colophon.html#photographs"


def image_credit(photo, title):
    """Structured data naming the photographer, for search engines (Google
    Images shows it as the credit). It sits in the page itself because
    Cloudflare drops all metadata from the AVIF and WebP copies it serves.
    contentUrl is the same address as the photograph's src on its page.
    license and acquireLicensePage both point at the colophon paragraph
    that says the photographs need permission and how to ask."""
    value = {"@context": "https://schema.org", "@type": "ImageObject",
             "contentUrl": ORIGIN + cf_image(photo, OG_WIDTH),
             "name": title, "description": photo["alt"],
             "creator": {"@type": "Person", "name": "Faisal Henar", "url": ORIGIN + "/"},
             "creditText": "Faisal Henar",
             "copyrightNotice": "\u00a9 Faisal Henar",
             "license": IMAGE_RIGHTS_URL,
             "acquireLicensePage": IMAGE_RIGHTS_URL}
    text = json.dumps(value, ensure_ascii=False, indent=2).replace("</", "<\\/")
    return '\n<script type="application/ld+json">\n' + text + '\n</script>'


# ---------- what is known about one photograph ----------

def photo_url(photo_id):
    return f"{ROOM_URL}p/{photo_id}/"


def out_path(url):
    """The file a site address is served from."""
    return os.path.join(ROOT, *url.strip("/").split("/"), "index.html")


SHEET_ADDRESSES_VERSION = 1
_SHEET_ADDRESSES = {}


def configure_sheet_addresses(sheets):
    used = {}
    _SHEET_ADDRESSES.clear()
    for sheet in sheets:
        address = sheet.get("address", sheet["id"])
        previous = sheet.get("previous_addresses", [])
        if not isinstance(previous, list) or any(not isinstance(x, str) for x in previous):
            raise SystemExit("ERROR: invalid previous sheet addresses.")
        for name in {sheet["id"], address, *previous}:
            if not isinstance(name, str) or len(name) > 100 or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name) or name == "index":
                raise SystemExit("ERROR: invalid sheet address.")
            if name in used and used[name] != sheet["id"]:
                raise SystemExit("ERROR: colliding sheet addresses.")
            used[name] = sheet["id"]
        _SHEET_ADDRESSES[sheet["id"]] = address


def sheet_url(sheet_id):
    return f"{SHEETS_URL}{_SHEET_ADDRESSES.get(sheet_id, sheet_id)}/"


def fmt_day(date, year=True):
    y, m, d = date.split("-")
    return f"{int(d)} {MONTHS[int(m) - 1]}" + (f" {y}" if year else "")


def fmt_moment(stamp):
    """'2026-06-08T11:05' -> '8 June 2026, 11:05'."""
    date, clock = stamp.split("T")
    return f"{fmt_day(date)}, {clock}"


def fmt_range(first, last):
    """A date or date range from two 'YYYY-MM-DD' strings."""
    if first == last: return fmt_day(first)
    if first[:7] == last[:7]: return f"{int(first[8:])} to {fmt_day(last)}"
    if first[:4] == last[:4]: return f"{fmt_day(first, year=False)} to {fmt_day(last)}"
    return f"{fmt_day(first)} to {fmt_day(last)}"


class Room:
    """The four data files, joined: everything a page needs about a photograph."""

    def __init__(self, photos, sheets, walls, meta):
        self.sheets, self.walls, self.meta = sheets, walls, meta
        # photo-meta "alt" overrides photos.json until the edit reaches it.
        self.photos = {i: dict(p, alt=meta.get(i, {}).get("alt") or p["alt"]) for i, p in photos.items()}
        self.sheet_of = {i: s for s in sheets for i in s["frames"]}
        self.wall_of = {p["id"]: (t, n, p["title"]) for t in ("bw", "colour") for n, p in enumerate(walls[t], 1)}

    def frame_no(self, i):
        return self.sheet_of[i]["frames"].index(i) + 1

    def heading(self, i):
        if i in self.wall_of: return self.wall_of[i][2]
        return f"Frame {self.frame_no(i)}, {self.sheet_of[i]['title']}"

    def place_line(self, i):
        m = self.meta[i]
        return " · ".join(x for x in (m["place"], fmt_moment(m["captured"]) if m["captured"] else "") if x)

    def from_label(self, i):
        return f"From {self.sheet_of[i]['title']}, frame {self.frame_no(i)}"

    def from_href(self, i):
        return f"{sheet_url(self.sheet_of[i]['id'])}#frame-{self.frame_no(i)}"

    def wall_line(self, i):
        if i not in self.wall_of: return ""
        tone, n, _ = self.wall_of[i]
        return f"On the {WALL_LABELS[tone]} wall, place {n}"

    def wall_href(self, i):
        return f"{ROOM_URL}#wall-{self.wall_of[i][0]}" if i in self.wall_of else ""

    def viewer_attrs(self, i):
        """Everything room.js's viewer shows, on the link that opens it."""
        p = self.photos[i]
        attrs = {
            "data-v-src": original(p), "data-v-w": p["w"], "data-v-h": p["h"],
            "data-v-title": self.heading(i), "data-v-desc": p["alt"],
            "data-v-meta": self.place_line(i),
            "data-v-from": self.from_label(i), "data-v-from-href": self.from_href(i),
            "data-v-wall": self.wall_line(i), "data-v-wall-href": self.wall_href(i),
        }
        return " ".join(f'{k}="{esc(str(v))}"' for k, v in attrs.items())


# ---------- validation of the data ----------

def validate(photos, sheets, walls, meta, retired=None):
    problems = []
    seen = {}
    retired = retired or {"sheets": {}, "photos": {}}
    addresses = {name for s in sheets for name in {s["id"], s.get("address", s["id"]), *s.get("previous_addresses", [])}}
    for address in retired.get("sheets", {}):
        if address in addresses: problems.append(f"The retired sheet address {address} is still used by a sheet.")
    for i in retired.get("photos", {}):
        if i in photos: problems.append(f"{i} is retired but still in photos.json.")
    for sheet in sheets:
        for i in sheet["frames"]:
            if i in seen: problems.append(f"{i} is on two sheets: {seen[i]} and {sheet['id']}.")
            seen[i] = sheet["id"]
            if i not in photos: problems.append(f"{i} on sheet {sheet['id']} is not in photos.json.")
            if i not in meta: problems.append(f"{i} on sheet {sheet['id']} has no entry in photo-meta.json.")
        if len(sheet["frames"]) != len(set(sheet["frames"])): problems.append(f"Sheet {sheet['id']} lists a frame twice.")
        for i in sheet["circled"]:
            if i not in sheet["frames"]: problems.append(f"{i} is circled on {sheet['id']} but is not one of its frames.")
        if len(sheet["circled"]) > MAX_CIRCLED: problems.append(f"Sheet {sheet['id']} has {len(sheet['circled'])} circled; at most {MAX_CIRCLED}.")
    for i in meta:
        if i not in seen: problems.append(f"{i} is in photo-meta.json but on no sheet.")
        country = meta[i].get("country")
        if not isinstance(country, str) or not country.strip(): problems.append(f"{i} has no country in photo-meta.json.")
        elif not place_slug(country): problems.append(f"{i} has a country with no letters or digits in photo-meta.json.")
        if not meta[i].get("captured"): problems.append(f"{i} has no capture time, so it cannot be placed on Everything.")
    circled = {i for s in sheets for i in s["circled"]}
    for tone in ("bw", "colour"):
        prints = walls.get(tone, [])
        if len(prints) > MAX_WALL: problems.append(f"The {tone} wall has {len(prints)} prints; at most {MAX_WALL}.")
        for p in prints:
            i = p["id"]
            if i not in circled: problems.append(f"{i} hangs on the {tone} wall but is not circled on any sheet.")
            if i in meta and meta[i]["tone"] != tone: problems.append(f"{i} is {meta[i]['tone']} but hangs on the {tone} wall.")
            if not p.get("title"): problems.append(f"{i} on the {tone} wall has no title.")
    hung = [p["id"] for t in ("bw", "colour") for p in walls.get(t, [])]
    if len(hung) != len(set(hung)): problems.append("A print hangs twice.")
    if problems:
        raise SystemExit("ERROR: the photography room data does not hold together:\n  " + "\n  ".join(problems))


# ---------- validation of the pages ----------

ATTR_RE = re.compile(r'\s(href|src|srcset|data-orig|data-v-src|data-v-from-href|data-v-wall-href)="([^"]*)"')
ID_RE = re.compile(r'\sid="([^"]+)"')


def page_address(path):
    """'/photography/sheets/' for .../photography/sheets/index.html, '/note.html' for note.html."""
    relative = os.path.relpath(path, ROOT).replace(os.sep, "/")
    return "/" + (relative[:-len("index.html")] if relative.endswith("index.html") else relative)


def site_pages(generated):
    """Every HTML page in the site as it will be after this build: {address: text}."""
    pages = {}
    for folder, dirs, files in os.walk(ROOT):
        relative = os.path.relpath(folder, ROOT).replace(os.sep, "/")
        dirs[:] = [d for d in dirs if not d.startswith((".", "_")) and d != "node_modules"
                   and not (relative == "photography" and d == "photos")]
        for name in files:
            if name.endswith(".html"):
                path = os.path.join(folder, name)
                pages[page_address(path)] = read(path)
    pages.update({page_address(path): text for path, text in generated.items()})
    return pages


def check_pages(pages, redirects):
    """Rules for generated pages, then links across the whole site."""
    generated = {page_address(path): text for path, text in pages.items()}
    problems = []
    for url, text in generated.items():
        if f'<link rel="canonical" href="{ORIGIN}{url}">' not in text: problems.append(f"{url}: canonical link missing or wrong.")
        if not re.search(r"<title>[^<]+</title>", text): problems.append(f"{url}: has no title.")
        noindex = re.search(r'<meta name="robots" content="noindex[^"]*">', text)
        if url in redirects:
            if not noindex: problems.append(f"{url}: a redirect page must be noindex.")
            if f'<meta http-equiv="refresh" content="0; url={redirects[url]}">' not in text: problems.append(f"{url}: does not refresh to {redirects[url]}.")
        else:
            if noindex: problems.append(f"{url}: is marked noindex.")
            if len(re.findall(r"<h1[\s>]", text)) != 1: problems.append(f"{url}: needs exactly one h1.")

    everywhere = site_pages(pages)
    ids = {url: set(ID_RE.findall(text)) for url, text in everywhere.items()}
    for url, text in everywhere.items():
        for attr, value in ATTR_RE.findall(text):
            refs = [part.strip().split(" ")[0] for part in value.split(", ")] if attr == "srcset" else [value]
            for ref in refs:
                if not ref or ref.startswith(("#", "mailto:", "tel:", "data:", "javascript:")): continue
                full = urljoin(ORIGIN + url, ref)
                parts = urlsplit(full)
                if f"{parts.scheme}://{parts.netloc}" != ORIGIN: continue
                path, frag = parts.path, parts.fragment
                if path.startswith("/cdn-cgi/image/"): path = "/" + path.split("/", 4)[4]
                if url not in generated and not path.startswith(ROOM_URL): continue
                if path in everywhere:
                    if frag and frag not in ids[path] and frag not in ("main", "top"): problems.append(f"{url}: {attr} {ref} points to a missing id.")
                    continue
                if not os.path.isfile(os.path.join(ROOT, *path.strip("/").split("/"))): problems.append(f"{url}: {attr} {ref} does not resolve.")
    if problems:
        raise SystemExit("ERROR: the photography pages have problems:\n  " + "\n  ".join(sorted(set(problems))))


# ---------- shared page parts ----------

def room_nav(section, total):
    """The room's own row of sections: plain text, the current one underlined."""
    items = [("wall", "The wall", ROOM_URL, ""), ("sheets", "Contact sheets", SHEETS_URL, ""),
             ("everything", "Everything", EVERYTHING_URL, f' <span class="room-nav-n">{total}</span>')]
    links = '<span class="room-nav-dot" aria-hidden="true">·</span>'.join(
        f'<a href="{href}"' + (' aria-current="page"' if key == section else '') + f'>{label}{extra}</a>'
        for key, label, href, extra in items)
    return f'<nav class="room-nav" aria-label="Photography room">{links}</nav>'


def head(title, description, url, versions, og_image=None, extra_head=""):
    og = og_image or ("https://faisalhenar.com/images/og-image.png", 1200, 630)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<link rel="icon" href="/favicon.ico" sizes="any">
<link rel="icon" type="image/png" sizes="32x32" href="/images/favicon-32x32.png">
<link rel="icon" type="image/png" sizes="16x16" href="/images/favicon-16x16.png">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<title>{esc(title)} · Faisal Henar</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{ORIGIN}{url}">
<meta property="og:title" content="{esc(title)} · Faisal Henar">
<meta property="og:description" content="{esc(description)}">
<meta property="og:type" content="website">
<meta property="og:url" content="{ORIGIN}{url}">
<meta property="og:image" content="{og[0]}">
<meta property="og:image:width" content="{og[1]}">
<meta property="og:image:height" content="{og[2]}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)} · Faisal Henar">
<meta name="twitter:description" content="{esc(description)}">
<meta name="twitter:image" content="{og[0]}">
<link rel="preload" href="/photography/fonts/familjen-grotesk-latin.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/css/base.css?v={versions['base']}">
<link rel="stylesheet" href="{ASSETS_URL}room.css?v={ROOM_CSS_VERSION}">{extra_head}
<script src="{ASSETS_URL}room.js?v={ROOM_JS_VERSION}"></script>
<script data-goatcounter="https://falhenar.goatcounter.com/count" async src="/js/count.js"></script>
</head>
<body class="room">

  <a class="skip-link" href="#main">Skip to content</a>

  <header class="hub-topline" id="top" tabindex="-1">
    <a class="top-link" href="/">Faisal Henar / Paramaribo</a>
    <div class="hub-topline-right">
    <span class="section-label">II · Photography</span>
    <div class="menu" data-menu>
      <button class="menu-btn" type="button" aria-expanded="false" aria-controls="site-menu-panel" data-menu-btn>Menu</button>
      <nav class="menu-panel" id="site-menu-panel" data-menu-panel aria-label="Site sections">
        <a href="/">Home</a>
        <a href="/practice/">Practice</a>
        <a href="/photography/" class="current" aria-current="page">Photography</a>
        <a href="/elsewhere.html">Elsewhere</a>
        <a href="/note.html">A note from me</a>
        <a href="/contact.html">Contact</a>
      </nav>
    </div>
    </div>
  </header>
"""


def foot(versions):
    return f"""
  <footer class="site-footer">
    <nav class="footer-nav" aria-label="More">
      <a href="/note.html">A note from me</a>
      <a href="/contact.html">Contact</a>
      <a href="/elsewhere.html">Elsewhere</a>
    </nav>
    <div class="footer-meta">
      <span>© <span id="year"></span> Faisal Henar</span>
      <a href="/colophon.html">Built quietly, updated slowly</a>
    </div>
    <noscript>
      <nav class="footer-nav" aria-label="Site sections">
        <a href="/">Home</a>
        <a href="/practice/">Practice</a>
        <a href="/photography/">Photography</a>
      </nav>
    </noscript>
  </footer>

  <script src="/js/menu.js?v={versions['menu']}"></script>
</body>
</html>
"""


def crumbs(*links):
    return '<p class="room-crumb">' + " · ".join(f'<a href="{href}">{esc(text)}</a>' for text, href in links) + "</p>"


def title_row(h1, section, total):
    """The page's h1 and the room's sections on one line (under it on a phone)."""
    return f"""    <div class="room-title">
      <h1>{h1}</h1>
      {room_nav(section, total)}
    </div>"""


def wall_mark(room, i, cls="wall-mark"):
    """'b/w 11' or 'colour 5' in grease pencil, for a frame that hangs on a wall."""
    if i not in room.wall_of: return ""
    tone, place, _ = room.wall_of[i]
    return f'<span class="{cls}" aria-hidden="true">{jitter_spans(f"{MARK_WORDS[tone]} {place}", seed_of(i) + 3)}</span>'


def on_wall(room, sheet):
    return sum(1 for i in sheet["frames"] if i in room.wall_of)


def mini_sheet(room, sheet, limit=None, draw=False, sizes="90px"):
    """A contact sheet drawn small: its edge line, its frames, circles and wall marks."""
    frames = sheet["frames"][:limit] if limit else sheet["frames"]
    cells = []
    for k, i in enumerate(frames, 1):
        circled = i in sheet["circled"]
        ring = circle_svg(i, "" if draw else " circle--small") if circled else ""
        cls = "mini-frame" + (" frame--circled" if circled and draw else "") + (" is-marked" if i in room.wall_of else "")
        cells.append(f'<span class="{cls}">{img_tag(room.photos[i], sizes, 400, (400,))}'
                     f'<span class="mini-no">{k} ▸ {k}A</span>{ring}{wall_mark(room, i, "mini-mark")}</span>')
    n = len(sheet["frames"])
    return (f'<span class="mini-edge">faisalhenar.com ▸ {esc(sheet["title"])} ▸ {n} frame{"" if n == 1 else "s"}</span>'
            f'<span class="mini-grid" style="--cols:{len(frames) if len(frames) <= 5 else math.ceil(len(frames) / 2)}">{"".join(cells)}</span>')


# ---------- the wall ----------

def fastener(photo_id):
    kind = random.Random(seed_of(photo_id) + 7).choice(FASTENERS)
    return f'<span class="fastener fastener--{kind}" aria-hidden="true"></span>'


def wall_height(room, tone):
    prints = room.walls[tone]; photos = room.photos
    portrait = {p["id"] for p in prints if photos[p["id"]]["h"] > photos[p["id"]]["w"]}
    return board_layout([p["id"] for p in prints], WALL_SEEDS[tone], portrait, top=60 + BOARD_HEAD)[1] + 50


def wall_section(room, tone, card=""):
    prints = room.walls[tone]; photos = room.photos
    portrait = {p["id"] for p in prints if photos[p["id"]]["h"] > photos[p["id"]]["w"]}
    positions, height = board_layout([p["id"] for p in prints], WALL_SEEDS[tone], portrait, top=60 + BOARD_HEAD)
    other = "colour" if tone == "bw" else "bw"
    figures, items = [], []
    for n, (p, pos) in enumerate(zip(prints, positions), 1):
        i = p["id"]; photo = photos[i]
        shape = "portrait" if i in portrait else "landscape"
        from_link = f'<a href="{room.from_href(i)}">{esc(room.sheet_of[i]["title"])}, frame {room.frame_no(i)}</a>'
        figures.append(f"""          <figure class="print print--{shape}" style="--x:{pos['x']};--y:{pos['y']};--w:{pos['w']};--rot:{pos['rot']}deg;--i:{n - 1}">
            <a class="print-photo" href="{photo_url(i)}" {room.viewer_attrs(i)}>{img_tag(photo, "(max-width: 999px) 42vw, 22vw")}</a>
            {fastener(i)}
            <span class="pencil" aria-hidden="true">{jitter_spans(str(n), seed_of(i) + 1)}</span>
            <figcaption class="print-cap"><span class="print-title">{esc(p['title'])}</span> <span class="print-from">from {from_link}</span></figcaption>
          </figure>""")
        items.append(f'          <li><span class="list-n">{n}</span> <span class="list-title">{esc(p["title"])}</span> <span class="list-from">from {from_link}</span></li>')
    return f"""    <section class="wall wall--{tone}" id="wall-{tone}" data-wall="{tone}" aria-labelledby="wall-{tone}-title">
      <div class="wall-tools js-only" role="group" aria-label="Walls">
        <button type="button" data-show="both">Both walls</button>
        <button type="button" data-enlarge="{other}">{WALL_NAMES[other]} wall</button>
      </div>
      <div class="board-frame">
        <div class="board" style="--h:{height + 50};--hmax:{max(wall_height(room, t) for t in ('bw', 'colour'))}" data-board="{tone}" data-v-list data-v-context="{WALL_NAMES[tone]} wall">
          <div class="wall-head">
            <h2 id="wall-{tone}-title">{WALL_NAMES[tone]} <span class="wall-count">{len(prints)} prints</span></h2>
          </div>{card}
{chr(10).join(figures)}
          <button class="wall-enlarge js-only" type="button" data-enlarge="{tone}" aria-controls="wall-{tone}">Enlarge</button>
        </div>
      </div>
      <ol class="wall-list">
{chr(10).join(items)}
      </ol>
    </section>"""


def work_table(room):
    """Three things on a ledge under the walls: the latest sheet, the stack of sheets, the print box."""
    latest = next(s for s in room.sheets if s["kind"] not in ("loose", "between"))
    n, k = len(latest["frames"]), on_wall(room, latest)
    note = latest["line"] or (f"{n} frames, {k} on the wall" if k else f"{n} frames")
    stack_cells = "".join(
        f'<span class="stack-cell">{img_tag(room.photos[i], "60px", 400, (400,))}</span>' for i in latest["frames"][:4])
    stack_cells += '<span class="stack-cell"></span>' * (8 - min(4, n))
    total = len(room.sheet_of)
    return f"""    <div class="work-table">
      <a class="table-obj table-obj--latest" href="{sheet_url(latest['id'])}">
        <span class="table-thing" aria-hidden="true">
          <span class="table-sheet">{mini_sheet(room, latest, TABLE_FRAMES, sizes="70px")}<span class="table-note"><span class="table-clip"></span>{jitter_spans(note, seed_of(latest['id']) + 9)}</span></span>
        </span>
        <span class="table-ledge" aria-hidden="true"></span>
        <span class="table-label">Latest sheet</span>
        <span class="table-line">{esc(latest['title'])} →</span>
      </a>
      <a class="table-obj table-obj--stack" href="{SHEETS_URL}">
        <span class="table-thing" aria-hidden="true">
          <span class="stack">
            <span class="stack-sheet"></span><span class="stack-sheet"></span><span class="stack-sheet"></span>
            <span class="stack-sheet stack-top"><span class="mini-edge">{esc(latest['title'])}</span><span class="stack-grid">{stack_cells}</span></span>
          </span>
        </span>
        <span class="table-ledge" aria-hidden="true"></span>
        <span class="table-label">Contact sheets</span>
        <span class="table-line">{len(room.sheets)} sheets, newest on top →</span>
      </a>
      <a class="table-obj table-obj--box" href="{EVERYTHING_URL}">
        <span class="table-thing" aria-hidden="true">
          <span class="box">
            <span class="box-print"></span><span class="box-print"></span><span class="box-print"></span>
            <span class="box-body"><span class="box-card"><span class="box-card-word">everything</span><span class="box-card-n">{total}</span></span></span>
          </span>
        </span>
        <span class="table-ledge" aria-hidden="true"></span>
        <span class="table-label">Everything</span>
        <span class="table-line">every photograph I kept →</span>
      </a>
    </div>"""


def wall_page(room, versions):
    description = ("Walks, contact sheets, and the photographs I'd pin on my own wall. "
                   "Black-and-white and colour street photographs from Paramaribo and my travels.")
    card = """
          <div class="index-card"><span class="index-pin" aria-hidden="true"></span><p class="room-line">Two walls: one in black and white, one in colour. Each photograph was circled on a contact sheet first.</p></div>"""
    body = f"""
  <main id="main" tabindex="-1" class="room-main">
    <div class="room-head room-head--wall">
{title_row("The wall", "wall", len(room.sheet_of))}
    </div>

    <div class="walls-stage">
      <div class="wall-switch js-only" role="group" aria-label="Choose a wall">
        <button type="button" data-pick="bw" aria-pressed="true">black and white</button>
        <button type="button" data-pick="colour" aria-pressed="false">colour</button>
      </div>
      <div class="walls" data-walls>
{wall_section(room, "bw", card)}
{wall_section(room, "colour")}
      </div>
    </div>

{work_table(room)}
  </main>
"""
    return head("Photography", description, ROOM_URL, versions) + body + foot(versions)


# ---------- the contact sheets ----------

def sheet_meta_line(room, sheet, with_times=True):
    parts = []
    if sheet["places"]: parts.append(", ".join(sheet["places"]))
    stamps = sorted(room.meta[i]["captured"] for i in sheet["frames"] if room.meta[i]["captured"])
    if stamps:
        if with_times:
            same_day = stamps[0][:10] == stamps[-1][:10]
            show = (lambda s: s[11:]) if same_day else (lambda s: f"{fmt_day(s[:10], year=False)} {s[11:]}")
            parts.append(f"{show(stamps[0])} to {show(stamps[-1])}")
        else:
            parts.append(fmt_range(stamps[0][:10], stamps[-1][:10]))
    n = len(sheet["frames"])
    parts.append(f"{n} frame{'' if n == 1 else 's'}")
    return " · ".join(esc(p) for p in parts)


def frame_times(room, sheet):
    """{frame number: 'HH:MM'} for a walk or a day taken on one date, else {}."""
    if sheet["kind"] not in ("walk", "day"): return {}
    stamps = [room.meta[i]["captured"] or "" for i in sheet["frames"]]
    if not all(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d", s) for s in stamps): return {}
    if len({s[:10] for s in stamps}) != 1: return {}
    return {k: s[11:] for k, s in enumerate(stamps, 1)}


def note_card(text, cls=""):
    return f'<div class="note-card{cls}"><span class="note-clip" aria-hidden="true"></span><p>{esc(text)}</p></div>'


def binder(room, sheet):
    """Links to the sheets either side, each with the edge of that sheet peeking in."""
    at = room.sheets.index(sheet)
    earlier = room.sheets[at + 1] if at + 1 < len(room.sheets) else None
    later = room.sheets[at - 1] if at > 0 else None
    links = []
    for other, way, word in ((earlier, "earlier", "← Earlier sheet"), (later, "later", "Later sheet →")):
        if not other: continue
        thumb = (other["circled"] or other["frames"])[0]
        links.append(f"""      <a class="binder-link binder-link--{way}" href="{sheet_url(other['id'])}" data-binder="{way}">
        <span class="binder-edge" aria-hidden="true">{img_tag(room.photos[thumb], "60px", 400, (400,))}</span>
        <span class="binder-text"><span class="binder-way">{word}</span> <span class="binder-title">{esc(other['title'])}</span></span>
      </a>""")
    return f"""    <nav class="binder" aria-label="Other sheets">
{chr(10).join(links)}
    </nav>
    <p class="swipe-hint" data-swipe-hint hidden>Swipe for the next sheet</p>"""


def sheet_page(room, sheet, versions):
    n = len(sheet["frames"])
    times = frame_times(room, sheet)
    frames = []
    for k, i in enumerate(sheet["frames"], 1):
        photo = room.photos[i]
        circled = i in sheet["circled"]
        extra = ""
        if circled: extra += "\n          " + circle_svg(i)
        if i in room.wall_of: extra += "\n          " + wall_mark(room, i)
        label = f"Frame {k}" + (f", {times[k]}" if k in times else "") + (", circled" if circled else "")
        if i in room.wall_of: label += f", place {room.wall_of[i][1]} on the {WALL_LABELS[room.wall_of[i][0]]} wall"
        place = f'<span class="frame-place">{esc(room.meta[i]["place"])}</span>' if sheet["kind"] in ("loose", "between") and room.meta[i]["place"] else ""
        clock = f'<span class="frame-time" aria-hidden="true"> · {times[k]}</span>' if k in times else ""
        frames.append(f"""        <figure class="frame{' frame--circled' if circled else ''}{' is-marked' if i in room.wall_of else ''}" id="frame-{k}" data-frame="{k}">
          <a class="frame-photo" href="{photo_url(i)}" {room.viewer_attrs(i)} aria-describedby="frame-{k}-cap">{img_tag(photo, "(max-width: 559px) 45vw, (max-width: 999px) 30vw, 19vw", 400)}</a>
          <figcaption class="frame-cap" id="frame-{k}-cap"><span class="sr-only">{esc(label)}</span><span aria-hidden="true">{k} ▸ {k}A</span>{clock}{place}</figcaption>{extra}
        </figure>""")
    k_wall = on_wall(room, sheet)
    red = f' · <span class="on-wall">{k_wall} on the wall</span>' if k_wall else ""
    card = "\n      " + note_card(sheet["line"]) if sheet["line"] else ""
    description = f"A contact sheet of photographs by Faisal Henar: {sheet['title']}, {n} frames."
    transition = '\n<style>@media (prefers-reduced-motion: no-preference){ @view-transition{ navigation: auto; } }</style>'
    body = f"""
  <main id="main" tabindex="-1" class="room-main">
    <div class="room-head room-head--sheet">
      <div class="room-top">
        <a class="room-back" href="{SHEETS_URL}">← All contact sheets</a>
        {room_nav("sheets", len(room.sheet_of))}
      </div>
      <div class="sheet-head">
        <div>
          <h1>{esc(sheet['title'])}</h1>
          <p class="sheet-meta">{sheet_meta_line(room, sheet)}{red}</p>
        </div>{card}
      </div>
    </div>
    <div class="sheet" data-sheet>
      <p class="sheet-edge" aria-hidden="true">faisalhenar.com ▸ {esc(sheet['title'])} ▸ {n} frames</p>
      <div class="sheet-grid" data-v-list data-v-context="{esc(sheet['title'])}">
{chr(10).join(frames)}
      </div>
    </div>

{binder(room, sheet)}
  </main>
"""
    return head(sheet["title"], description, sheet_url(sheet["id"]), versions, extra_head=transition) + body + foot(versions)


def sheet_country(room, sheet):
    countries = {room.meta[i]["country"] for i in sheet["frames"]}
    return countries.pop() if len(countries) == 1 and sheet["kind"] != "loose" else None


def sheet_days(room, sheet):
    return sorted(room.meta[i]["captured"][:10] for i in sheet["frames"])


def trip_dividers(room):
    """{index of a sheet: divider markup} at the start of each run of sheets from one
    country away from home (HOME_COUNTRY), wherever the run falls, the newest included.
    Home is never labelled: Paramaribo is the room's ground, not a trip. A single sheet
    from abroad carries its own title and gets no divider."""
    out, k = {}, 0
    sheets = room.sheets
    while k < len(sheets):
        country = sheet_country(room, sheets[k])
        end = k
        while end + 1 < len(sheets) and country and sheet_country(room, sheets[end + 1]) == country: end += 1
        if country and country != HOME_COUNTRY and end > k:
            days = sorted(d for s in sheets[k:end + 1] for d in sheet_days(room, s))
            months = sorted({d[:7] for d in days})
            names = [MONTHS[int(m[5:]) - 1] for m in months]
            when = names[0] if len(names) == 1 else (" and ".join(names) if len(names) == 2 else f"{names[0]} to {names[-1]}")
            out[k] = (f'<div class="trip-divider"><span class="trip-name">{esc(country)}, {when}</span>'
                      f'<span class="trip-rule" aria-hidden="true"></span>'
                      f'<span class="trip-meta">{end - k + 1} sheets · {fmt_range(days[0], days[-1])}</span></div>')
        k = end + 1
    return out


def sheets_index(room, versions):
    entries = []
    dividers = trip_dividers(room)
    month_seen = set()
    for at, sheet in enumerate(room.sheets):
        month = ""
        if sheet["kind"] != "loose":
            newest = sheet_days(room, sheet)[-1]
            if newest[:7] not in month_seen:
                month_seen.add(newest[:7])
                month = (f'<p class="sheet-month">{MONTHS[int(newest[5:7]) - 1]}'
                         f' <span class="sheet-year">{newest[:4]}</span></p>')
        k = on_wall(room, sheet)
        hand = ""
        if sheet["line"] or k:
            hand = '\n          <p class="sheet-hand">' + (esc(sheet["line"]) + " " if sheet["line"] else "") + (f'<span class="on-wall">{k} on the wall</span>' if k else "") + "</p>"
        tilt = (0.3 + random.Random(seed_of(sheet["id"])).random() * 0.4) * (-1 if at % 2 == 0 else 1)
        entries.append(f"""      <li class="sheet-entry" style="--tilt:{tilt:.2f}deg">{dividers.get(at, "")}
        <div class="sheet-margin">{month}</div>
        <a class="sheet-mini" href="{sheet_url(sheet['id'])}" tabindex="-1" aria-hidden="true">{mini_sheet(room, sheet, draw=True)}</a>
        <div class="sheet-note">
          <h2><a href="{sheet_url(sheet['id'])}">{esc(sheet['title'])}</a></h2>
          <p class="sheet-meta">{sheet_meta_line(room, sheet, with_times=False)}</p>{hand}
        </div>
      </li>""")
    description = "Every contact sheet in Faisal Henar's photography room: each walk, day and trip, newest first."
    body = f"""
  <main id="main" tabindex="-1" class="room-main">
    <div class="room-head">
{title_row("Contact sheets", "sheets", len(room.sheet_of))}
      <p class="room-line">Every walk, day and trip, newest first. Circled frames are the ones that made it onto a wall.</p>
    </div>

    <ol class="sheet-list" data-sheets>
{chr(10).join(entries)}
    </ol>
  </main>
"""
    return head("Contact sheets", description, SHEETS_URL, versions) + body + foot(versions)


# ---------- a page per photograph ----------

def photo_page(room, i, versions):
    photo = room.photos[i]; sheet = room.sheet_of[i]; k = room.frame_no(i)
    frames = sheet["frames"]
    prev_id = frames[k - 2] if k > 1 else None
    next_id = frames[k] if k < len(frames) else None
    nav = []
    if prev_id: nav.append(f'<a class="step step--prev" href="{photo_url(prev_id)}" rel="prev">&larr; Frame {k - 1}</a>')
    if next_id: nav.append(f'<a class="step step--next" href="{photo_url(next_id)}" rel="next">Frame {k + 1} &rarr;</a>')
    lines = []
    if room.place_line(i): lines.append(f'<p class="photo-meta">{esc(room.place_line(i))}</p>')
    lines.append(f'<p class="photo-from"><a href="{room.from_href(i)}">{esc(room.from_label(i))}</a></p>')
    if i in room.wall_of: lines.append(f'<p class="photo-wall"><a href="{room.wall_href(i)}">{esc(room.wall_line(i))}</a></p>')
    og_h = round(OG_WIDTH * photo["h"] / photo["w"])
    og = (f"{ORIGIN}{cf_image(photo, OG_WIDTH)}", OG_WIDTH, og_h)
    body = f"""
  <main id="main" tabindex="-1" class="room-main photo-main">
    <div class="room-top">
      {crumbs((sheet["title"], sheet_url(sheet["id"])))}
      {room_nav("sheets", len(room.sheet_of))}
    </div>
    <figure class="photo">
      <div class="photo-frame">{img_tag(photo, "(max-width: 760px) 100vw, 90vw", 1200, PAGE_WIDTHS, lazy=False)}</div>
      <figcaption class="photo-cap">
        <h1>{esc(room.heading(i))}</h1>
        <p class="photo-desc">{esc(photo['alt'])}</p>
        {chr(10).join("        " + l if n else l for n, l in enumerate(lines))}
      </figcaption>
    </figure>
    <nav class="photo-steps" aria-label="Frames on this sheet">
      {chr(10).join(nav)}
    </nav>
  </main>
"""
    return (head(room.heading(i), photo["alt"], photo_url(i), versions, og, extra_head=image_credit(photo, room.heading(i)))
            + body + foot(versions))


# ---------- everything ----------

def everything_page(room, versions):
    order = sorted(room.sheet_of, key=lambda i: (room.meta[i]["captured"], i), reverse=True)
    months, current = [], None
    for i in order:
        key = room.meta[i]["captured"][:7]
        if key != current:
            months.append((key, [])); current = key
        months[-1][1].append(i)
    sections = []
    for key, ids in months:
        y, m = key.split("-")
        items = []
        for i in ids:
            p = room.photos[i]; r = p["w"] / p["h"]
            tilt = random.Random(seed_of(i) + 11).uniform(-0.9, 0.9)
            sizes = f'(max-width: 760px) {round(r * ROW_HEIGHT["phone"] * 1.25)}px, {round(r * ROW_HEIGHT["computer"] * 1.25)}px'
            items.append(
                f'          <a class="ev-item" href="{photo_url(i)}" style="--r:{r:.4f};--tilt:{tilt:.2f}deg" '
                f'data-place="{place_slug(room.meta[i]["country"])}" data-tone="{room.meta[i]["tone"]}" {room.viewer_attrs(i)}>'
                f'{img_tag(p, sizes, 300, EVERYTHING_WIDTHS)}'
                f'<span class="ev-cap" aria-hidden="true">{esc(room.heading(i))}</span></a>')
        count = len(ids)
        sections.append(f"""      <section class="ev-month" aria-labelledby="month-{key}" data-month>
        <div class="ev-month-row">
          <h2 class="ev-month-head" id="month-{key}">{MONTHS[int(m) - 1]} {y}</h2>
          <span class="ev-month-n" data-month-count>{count} print{"" if count == 1 else "s"}</span>
        </div>
        <div class="ev-grid">
{chr(10).join(items)}
        </div>
      </section>""")

    def group(name, label, options):
        buttons = "".join(
            f'\n          <button type="button" data-filter="{name}" data-value="{value}" aria-pressed="' + ("true" if value == "all" else "false") + f'">{text}</button>'
            for value, text in options)
        return f"""        <div class="filter-group" role="group" aria-label="{label}">
          <span class="filter-label" aria-hidden="true">{label}</span>{buttons}
        </div>"""

    total = len(order)
    countries = sorted({room.meta[i]["country"] for i in room.meta}, key=str.casefold)
    places = [("all", "All")] + [(place_slug(c), esc(c)) for c in countries]
    tones = [("all", "All"), ("bw", "Black and white"), ("colour", "Colour")]
    description = "Every photograph in Faisal Henar's photography room, newest first, by place and by black and white or colour."
    body = f"""
  <main id="main" tabindex="-1" class="room-main">
    <div class="room-head">
{title_row("Everything", "everything", total)}
      <p class="room-line">Every photograph I kept, newest first.</p>
      <p class="ev-look"><a href="{photo_url(order[0])}" data-look>Look through them one by one</a></p>
    </div>

    <div class="filters js-only" data-filters>
{group("place", "Place", places)}
{group("tone", "Tone", tones)}
      <p class="filter-count" aria-live="polite">Showing <span data-count>{total}</span> of {total}</p>
    </div>

    <div class="ev-box">
      <div class="everything" data-everything data-v-list data-v-context="Everything">
{chr(10).join(sections)}
      </div>
      <span class="ev-box-label" aria-hidden="true">{jitter_spans(f"everything · {total}", seed_of("everything"))}</span>
    </div>
  </main>
"""
    return head("Everything", description, EVERYTHING_URL, versions) + body + foot(versions)


def check_everything(text, ids):
    """Every photograph exactly once on Everything."""
    found = re.findall(r'class="ev-item" href="/photography/p/([^/]+)/"', text)
    counts = {i: found.count(i) for i in set(found) | set(ids)}
    wrong = sorted(f"{i} appears {n} times" for i, n in counts.items() if n != 1)
    if wrong:
        raise SystemExit("ERROR: Everything must show every photograph exactly once:\n  " + "\n  ".join(wrong))


# ---------- older addresses ----------

def redirect_page(old_url, new_url, versions):
    """A page left at an old address: refresh straight to the new one.

    GitHub Pages has no server redirects. Like the withdrawn Reflection
    pages, it keeps its own canonical and is noindex, so it stays out of
    the sitemap and search engines follow the refresh instead.
    """
    target = ORIGIN + new_url
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="robots" content="noindex, follow">
<meta http-equiv="refresh" content="0; url={new_url}">
<link rel="icon" href="/favicon.ico" sizes="any">
<title>This page has moved · Faisal Henar</title>
<meta name="description" content="This page has moved to {target}">
<link rel="canonical" href="{ORIGIN}{old_url}">
<meta property="og:title" content="This page has moved · Faisal Henar">
<meta property="og:description" content="This page has moved to {target}">
<meta property="og:type" content="website">
<meta property="og:url" content="{ORIGIN}{old_url}">
<meta property="og:image" content="https://faisalhenar.com/images/og-image.png">
<link rel="stylesheet" href="/css/base.css?v={versions['base']}">
<link rel="stylesheet" href="{ASSETS_URL}room.css?v={ROOM_CSS_VERSION}">
</head>
<body class="room">
  <main id="main" class="room-main">
    <div class="room-head">
      <p class="room-line">This page has moved to <a href="{new_url}">{target}</a>.</p>
    </div>
  </main>
</body>
</html>
"""


def redirects(room, retired=None):
    """{old address: new address} for every page the room ever had elsewhere."""
    moved = {OLD_INDEX_URL: EVERYTHING_URL, PREVIEW_URL: ROOM_URL,
             PREVIEW_URL + "sheets/": SHEETS_URL, PREVIEW_URL + "everything/": EVERYTHING_URL}
    retired = retired or {}
    live = {s["id"] for s in room.sheets}
    for address in retired.get("sheets", {}):
        moved[f"{SHEETS_URL}{address}/"] = SHEETS_URL
        moved[f"{PREVIEW_URL}sheets/{address}/"] = SHEETS_URL
    for i, sheet_id in retired.get("photos", {}).items():
        target = sheet_url(sheet_id) if sheet_id in live else SHEETS_URL
        moved[photo_url(i)] = target
        moved[f"{PREVIEW_URL}p/{i}/"] = target
    for sheet in room.sheets:
        moved[f"{PREVIEW_URL}sheets/{sheet['id']}/"] = sheet_url(sheet["id"])
        current = sheet.get("address", sheet["id"])
        for old in {sheet["id"], *sheet.get("previous_addresses", [])}:
            if old != current:
                moved[f"{SHEETS_URL}{old}/"] = sheet_url(sheet["id"])
            moved[f"{PREVIEW_URL}sheets/{old}/"] = sheet_url(sheet["id"])
        moved[f"{PREVIEW_URL}sheets/{current}/"] = sheet_url(sheet["id"])
    for i in room.sheet_of:
        moved[f"{PREVIEW_URL}p/{i}/"] = photo_url(i)
    return moved


# ---------- the sitemap ----------

SITEMAP = os.path.join(ROOT, "sitemap.xml")
SITEMAP_MARKS = ("<!-- BUILD:photography -->", "<!-- /BUILD:photography -->")


def sitemap_block(room):
    """The room's entries in sitemap.xml: the wall, the contact sheets, each
    sheet and Everything. The photograph pages are public and linked from
    their contact sheet, but are deliberately left out so the sitemap lists
    only the pages we ask search engines to read first. A sheet's date is
    the newest `added` among its frames; the room's, the newest of all."""
    def url(loc, lastmod=None):
        rows = ["  <url>", f"    <loc>{ORIGIN}{loc}</loc>"]
        if lastmod: rows.append(f"    <lastmod>{lastmod}</lastmod>")
        return rows + ["  </url>"]
    newest = max(room.photos[i]["added"] for i in room.sheet_of)
    rows = url(ROOM_URL, newest) + url(SHEETS_URL, newest)
    for sheet in room.sheets:
        rows += url(sheet_url(sheet["id"]), max(room.photos[i]["added"] for i in sheet["frames"]))
    rows += url(EVERYTHING_URL, newest)
    return "\n".join(rows)


def revised_sitemap(room):
    text = read(SITEMAP)
    start, end = text.find(SITEMAP_MARKS[0]), text.find(SITEMAP_MARKS[1])
    if start < 0 or end < start:
        raise SystemExit("ERROR: sitemap.xml has no BUILD:photography markers.")
    return text[:start + len(SITEMAP_MARKS[0])] + "\n" + sitemap_block(room) + "\n" + text[end:]


# ---------- main ----------

def main():
    photos = {p["id"]: p for p in load("photos.json")}
    sheet_data = load("sheets.json")
    sheets = sheet_data["sheets"]
    retired = sheet_data.get("retired", {"sheets": {}, "photos": {}})
    configure_sheet_addresses(sheets)
    walls = load("walls.json")
    meta = load("photo-meta.json")
    validate(photos, sheets, walls, meta, retired)
    room = Room(photos, sheets, walls, meta)

    folio = read(os.path.join(ROOT, VERSION_SOURCE))
    base = re.search(r'css/base\.css\?v=(\d+)', folio)
    menu = re.search(r'js/menu\.js\?v=(\d+)', folio)
    if not base or not menu:
        raise SystemExit(f"ERROR: could not read the base.css and menu.js versions from {VERSION_SOURCE}.")
    versions = {"base": base.group(1), "menu": menu.group(1)}

    pages = {}
    if "wall" in BUILD:
        pages[out_path(ROOM_URL)] = wall_page(room, versions)
    if "sheets-index" in BUILD:
        pages[out_path(SHEETS_URL)] = sheets_index(room, versions)
    if "sheets" in BUILD:
        for sheet in sheets:
            pages[out_path(sheet_url(sheet["id"]))] = sheet_page(room, sheet, versions)
    if "photographs" in BUILD:
        for i in room.sheet_of:
            pages[out_path(photo_url(i))] = photo_page(room, i, versions)
    if "everything" in BUILD:
        path = out_path(EVERYTHING_URL)
        pages[path] = everything_page(room, versions)
        check_everything(pages[path], room.sheet_of)
    moved = redirects(room, retired) if "redirects" in BUILD else {}
    for old, new in moved.items():
        pages[out_path(old)] = redirect_page(old, new, versions)

    check_pages(pages, moved)

    home_path, home_markup = revised_homepage(photos)
    pages[home_path] = home_markup
    pages[SITEMAP] = revised_sitemap(room)

    written = 0
    for path, markup in pages.items():
        if not os.path.exists(path) or read(path) != markup:
            write(path, markup)
            written += 1
    print("Photography room: %d sheets, %d prints on the walls, %d pages and %d redirects built, %d rewritten."
          % (len(sheets), len(walls["bw"]) + len(walls["colour"]), len(pages) - len(moved), len(moved), written))


if __name__ == "__main__":
    main()

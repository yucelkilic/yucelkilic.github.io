#!/usr/bin/env python3
"""Static site generator for yucelkilic.github.io.

    python build.py            build into _site/
    python build.py --serve    build, then preview on http://localhost:8000

content/site.yml      name, menu, contact details, blog options
content/home.md       front page text
content/pages/*.yml   CV, research, teaching... (sections made of items)
content/ads.*         publications, written by update_papers.py; do not edit
content/papers.bib    publications and talks that NASA/ADS does not have
content/theses.yml    theses, shown on the publications page
content/posts/*       blog posts, Markdown (.md) or HTML (.html)
static/               copied as is
"""
import hashlib
import html
import json
import re
import shutil
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

import bibtexparser
import markdown
import yaml
from bibtexparser.bparser import BibTexParser
from jinja2 import Environment, FileSystemLoader, StrictUndefined
from markupsafe import Markup
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name
from pygments.util import ClassNotFound
from pylatexenc.latex2text import LatexNodes2Text

ROOT = Path(__file__).resolve().parent
CONTENT, STATIC, OUT = ROOT / "content", ROOT / "static", ROOT / "_site"
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]


def md(text):
    return Markup(markdown.markdown(text or "", extensions=["extra", "sane_lists"]))


def md_inline(text):
    return Markup(re.sub(r"^<p>(.*)</p>$", r"\1", str(md(text)), flags=re.S))


def slugify(text):
    text = text.translate(str.maketrans("çğıöşüÇĞİÖŞÜâîû", "cgiosucgiosuaiu")).lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


# --- publications -----------------------------------------------------------

JOURNALS = {
    r"\mnras": "Monthly Notices of the Royal Astronomical Society", r"\aap": "Astronomy & Astrophysics",
    r"\apj": "The Astrophysical Journal", r"\apjl": "The Astrophysical Journal Letters",
    r"\aj": "The Astronomical Journal", r"\icarus": "Icarus", r"\psj": "The Planetary Science Journal",
    r"\planss": "Planetary and Space Science", r"\nat": "Nature", r"\pasp": "PASP",
    r"A\&A": "Astronomy & Astrophysics", "Astronomy and Astrophysics": "Astronomy & Astrophysics",
}
LATEX = LatexNodes2Text(keep_comments=True)
ME = re.compile(r"^Y\S*\s+K[ıi]l[ıi][cç]$", re.I)


def tex(s):
    return re.sub(r"\s+", " ", LATEX.latex_to_text(s or "").replace("\xa0", " ")).strip()


def author_name(raw):
    name = tex(raw)
    if "," in name:
        last, first = (x.strip() for x in name.split(",", 1))
        name = f"{first} {last}"
    return unicodedata.normalize("NFC", name).replace("KiliÇ", "Kiliç")  # a typo in one NASA/ADS record


def author_html(raw):
    """Full list up to 12 names; longer ones are shortened around our own name."""
    names = [author_name(a) for a in re.split(r"\s+and\s+", raw or "") if a.strip()]
    et_al = bool(names) and names[-1].lower().startswith("et al")
    names = [n for n in names if n not in ("...", "…") and not n.lower().startswith("et al")]
    shown = [f"<strong>{html.escape(n)}</strong>" if ME.search(n) else html.escape(n) for n in names]
    if len(names) > 12:
        me = next((i for i, n in enumerate(names) if ME.search(n)), None)
        head = shown[:6] if me is None or me >= 6 else shown[:max(6, me + 1)]
        if me is not None and me >= len(head):
            head += ["…", shown[me]]
        rest = len(names) - len([h for h in head if h != "…"])
        return Markup(", ".join(head) + f" and {rest} more")
    text = ", ".join(shown[:-1]) + " & " + shown[-1] if len(shown) > 1 and not et_al else ", ".join(shown)
    return Markup(text + (" et al." if et_al else ""))


def read_bib(name):
    path = CONTENT / name
    source = path.read_text(encoding="utf-8") if path.exists() else ""
    db = bibtexparser.loads(source, BibTexParser(common_strings=True, ignore_nonstandard_types=False))
    found = len(re.findall(r"^@(?!comment|string|preamble)\w+\s*\{", source, re.M | re.I))
    if found != len(db.entries):
        sys.exit(f"{name}: {found} entries in the file but {len(db.entries)} parsed; check the braces")
    return source, db.entries


def kind_of(e, venue, ads):
    """Section of the publications page an entry belongs to; None leaves it out."""
    if ads:
        if ads["doctype"] in ("phdthesis", "mastersthesis", "proposal"):
            return None  # theses come from theses.yml, observing proposals are not listed
        if venue.startswith("GRB Coordinates"):
            return "circulars"
        if ads["doctype"] in ("article", "eprint", "letter"):
            return "articles"
        if ads["doctype"] in ("inbook", "book"):
            return "chapters"
        if ads["doctype"] in ("inproceedings", "abstract", "proceedings"):
            return "conferences"
        return "circulars" if ads["doctype"] == "circular" else "other"
    if "talk" in e.get("keywords", "") or e["ENTRYTYPE"] == "misc":
        return "talks"
    if e["ENTRYTYPE"] == "incollection":
        return "chapters"
    if "Circular" in venue:
        return "circulars"
    return "articles" if e["ENTRYTYPE"] == "article" and not venue.startswith("Proceedings") else "conferences"


def load_papers():
    """NASA/ADS records first, then whatever only papers.bib has."""
    info_file = CONTENT / "ads.json"
    info = json.loads(info_file.read_text(encoding="utf-8")) if info_file.exists() else {"records": {}}
    papers, by_key, known = [], {}, defaultdict(list)
    for name in ("ads.bib", "papers.bib"):
        source, entries = read_bib(name)
        add_papers(name, source, entries, info["records"] if name == "ads.bib" else {}, papers, by_key, known)

    papers.sort(key=lambda p: (-p["year"], -p["month"], p["title"]))
    groups = defaultdict(list)
    for p in papers:
        groups[p["kind"]].append(p)
    for g in groups.values():
        for i, p in enumerate(g):
            p["number"] = len(g) - i
    stats = None
    if info["records"]:
        cites = sorted((r["citations"] for r in info["records"].values()), reverse=True)
        stats = {"updated": date.fromisoformat(info["updated"]), "citations": sum(cites),
                 "refereed": sum(r["refereed"] for r in info["records"].values()),
                 "h": sum(c >= i for i, c in enumerate(cites, 1))}
    return groups, by_key, stats


def add_papers(name, source, entries, records, papers, by_key, known):
    for e in entries:
        title = re.sub(r"(?<=[A-Z])_(?=\d)", "", tex(e.get("title", "")).strip("{} "))  # 1995 SM_55
        year = re.search(r"\d{4}", e.get("year", ""))
        if not year:
            sys.exit(f"{name}: {e['ID']} has no year")
        # The same paper can be in both files, as a preprint in one of them.
        doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", e.get("doi", ""))
        same_title = [p for p in known[re.sub(r"\W+", "", title).lower()] if abs(p["year"] - int(year[0])) <= 1]
        same = same_title or (known[doi.lower()] if doi else []) or (known[e["eprint"]] if e.get("eprint") else [])
        if same:
            by_key[e["ID"]] = same[0]
            if same[0]["from_ads"] and name == "papers.bib":  # links on the site use the papers.bib key
                same[0].update(id=slugify(e["ID"]), from_ads=False)
            if e["ENTRYTYPE"] == "incollection":  # ADS lists some book chapters as preprints
                same[0].update(kind="chapters", venue=tex(e["booktitle"]))
            continue

        journal = e.get("journal", "").strip()
        venue = JOURNALS.get(journal) or tex(journal or e.get("booktitle") or e.get("event") or "")
        ads_info = records.get(e["ID"])
        kind = kind_of(e, venue, ads_info)
        if not kind:
            continue
        if venue.startswith("GRB Coordinates"):
            venue = "GRB Coordinates Network Circular"

        month = next((i for i, m in enumerate(MONTHS, 1)
                      if e.get("month", "").strip().lower()[:3] == m.lower()[:3]), 0)
        pages = tex(e.get("pages", "")).replace("--", "–")
        where = [x for x in (tex(e.get("volume", "")), pages) if x and x not in venue]
        ads = e.get("adsurl") or next((u for u in (e.get("url", ""),) if "adsabs" in u), "")
        url = e.get("url", "")
        links = []
        if ads:
            links.append(("NASA/ADS", re.sub(r"^https?://adsabs\.harvard\.edu", "https://ui.adsabs.harvard.edu", ads)))
        if doi:
            links.append(("DOI", f"https://doi.org/{doi}"))
        if e.get("eprint") and e.get("archiveprefix") == "ascl":  # software in the Astrophysics Source Code Library
            links.append(("ASCL", f"https://ascl.net/{e['eprint']}"))
        elif e.get("eprint"):
            links.append(("arXiv", f"https://arxiv.org/abs/{e['eprint']}"))
        if url and "adsabs" not in url and "doi.org" not in url and not (doi and "sciencedirect" in url):
            links.append(("PDF" if url.lower().endswith(".pdf") else "Link", "https:" + url if url.startswith("//") else url))
        bib = re.search(r"@\w+\s*\{\s*" + re.escape(e["ID"]) + r"\s*,.*?(?=\n@|\Z)", source, re.S)
        paper = {
            "id": slugify(e["ID"]), "key": e["ID"], "kind": kind, "title": title, "year": int(year[0]),
            "from_ads": name == "ads.bib",
            "month": month, "authors": author_html(e.get("author")), "venue": venue, "where": ", ".join(where),
            "note": tex(e.get("note", "")) if kind == "talks" and "peaker" in e.get("note", "") else "",
            "links": links, "abstract": tex(e.get("abstract", "")), "bibtex": bib[0].strip() if bib else "",
            "citations": ads_info["citations"] if ads_info else 0,
        }
        papers.append(paper)
        by_key[e["ID"]] = paper
        for k in (re.sub(r"\W+", "", title).lower(), doi.lower(), e.get("eprint")):
            if k:
                known[k].append(paper)


# --- blog -------------------------------------------------------------------

FRONT = re.compile(r"\A---\n(.*?)\n---\n(.*)\Z", re.S)
CODE = re.compile(r'<pre><code(?: class="language-([\w+-]+)")?>(.*?)</code></pre>', re.S)
FORMATTER = HtmlFormatter(nowrap=True)


def colorize(m):
    if not m[1]:
        return m[0]
    try:
        lexer = get_lexer_by_name("console" if m[1] == "bash" and m[2].lstrip().startswith("$ ") else m[1])
    except ClassNotFound:
        return m[0]
    return f'<pre><code class="hl">{highlight(html.unescape(m[2]), lexer, FORMATTER)}</code></pre>'


class MissingFiles:
    """Old uploads that are not in static/ yet: show a note, never a broken image."""

    LABEL = {"tr": ("Görsel arşivden henüz eklenmedi", "dosya henüz eklenmedi"),
             "en": ("Image not restored from the archive yet", "file not restored yet")}

    def __init__(self):
        self.paths = set()

    def missing(self, url):
        path = unquote(html.unescape(url)).split("?")[0].split("#")[0]
        if not re.match(r"/(wp-content|yamcinin_gucu)/", path) or (STATIC / path.lstrip("/")).is_file():
            return False
        self.paths.add(path)
        return True

    def fix(self, text, lang):
        image_note, file_note = self.LABEL.get(lang, self.LABEL["en"])

        def image(m):
            src = re.search(r'src="([^"]*)"', m[0])
            if src and self.missing(src[1]):
                name = html.escape(Path(unquote(html.unescape(src[1]))).name)
                return f'<span class="missing">{image_note}: {name}</span>'
            return m[0].replace("<img", '<img loading="lazy"', 1)

        def link(m):
            if not self.missing(m[1]):
                return m[0]
            return m[2] if "missing" in m[2] else f'{m[2]} <span class="missing-file">({file_note})</span>'

        text = re.sub(r"<img[^>]*>", image, text)
        return re.sub(r'<a href="(/[^"]*)"[^>]*>(.*?)</a>', link, text, flags=re.S)


def load_posts(site, missing):
    posts = []
    hidden = set(site["blog"].get("hide_categories") or [])
    names = site["blog"]["categories"]
    for path in sorted((CONTENT / "posts").iterdir()):
        if path.suffix not in (".md", ".html"):
            continue
        m = FRONT.match(path.read_text(encoding="utf-8"))
        if not m:
            sys.exit(f"{path.name}: missing front matter (--- block at the top)")
        meta, body = yaml.safe_load(m[1]), m[2]
        cats = meta.get("categories") or []
        if meta.get("draft") or hidden & set(cats):
            continue
        lang = meta.get("lang", "en")
        text = str(md(body)) if path.suffix == ".md" else body
        text = missing.fix(CODE.sub(colorize, text), lang)
        plain = html.unescape(re.sub(r"\s+", " ", re.sub(r"<pre>.*?</pre>|<[^>]+>", " ", text, flags=re.S))).strip()
        posts.append({
            "title": str(meta["title"]), "date": date.fromisoformat(str(meta["date"])), "lang": lang,
            "slug": meta.get("slug") or slugify(str(meta["title"])), "old_slug": meta.get("old_slug"),
            "categories": [names.get(c, c) for c in cats], "tags": meta.get("tags") or [],
            "body": Markup(text), "summary": plain[:180].rsplit(" ", 1)[0] + "…" if len(plain) > 180 else plain,
        })
    posts.sort(key=lambda p: (p["date"], p["slug"]), reverse=True)
    dup = [s for s, n in Counter(p["slug"] for p in posts).items() if n > 1]
    if dup:
        sys.exit(f"two posts share the same slug: {dup}")
    return posts


# --- output -----------------------------------------------------------------

def check_links(site_url):
    """Every internal link and image in the generated pages must exist."""
    bad = Counter()
    anchors = {}

    def ids(page):
        if page not in anchors:
            anchors[page] = set(re.findall(r'\sid="([^"]+)"', page.read_text(encoding="utf-8")))
        return anchors[page]

    for page in OUT.rglob("*.html"):
        text = page.read_text(encoding="utf-8")
        for url in set(re.findall(r'\s(?:href|src)="([^"]*)"', text)):
            u = html.unescape(url)
            if u.startswith(site_url):
                u = u[len(site_url):] or "/"
            if not u.startswith(("/", "#")) or u.startswith("//"):
                continue
            parts = urlsplit(u)
            target = OUT / unquote(parts.path).lstrip("/") if parts.path else page
            if target.is_dir():
                target /= "index.html"
            if not target.is_file() or (parts.fragment and target.suffix == ".html" and parts.fragment not in ids(target)):
                bad[u] += 1
    return bad


def build():
    site = yaml.safe_load((CONTENT / "site.yml").read_text(encoding="utf-8"))
    site["url"] = site["url"].rstrip("/")
    env = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=True, undefined=StrictUndefined,
                      trim_blocks=True, lstrip_blocks=True)
    env.filters.update(md=md, mdi=md_inline, slug=slugify)
    env.filters["longdate"] = lambda d: f"{d.day} {MONTHS[d.month - 1]} {d.year}"
    # Changes with the style and the icon, so browsers never show an old copy.
    version = hashlib.md5((STATIC / "css/site.css").read_bytes() + (STATIC / "img/icon.svg").read_bytes()).hexdigest()[:8]
    env.globals.update(site=site, year=date.today().year, version=version)

    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(STATIC, OUT, ignore=shutil.ignore_patterns(".DS_Store"))
    (OUT / ".nojekyll").touch()
    urls = []

    def write(url, template, **ctx):
        path = OUT / url.lstrip("/")
        path = path / "index.html" if url.endswith("/") else path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(env.get_template(template).render(url=url, **ctx), encoding="utf-8")
        if url.endswith("/") and template != "redirect.html":
            urls.append(url)

    (papers, by_key, stats), missing = load_papers(), MissingFiles()
    posts = load_posts(site, missing)

    write("/", "home.html", title=None, body=md((CONTENT / "home.md").read_text(encoding="utf-8")), posts=posts[:3])
    for path in sorted((CONTENT / "pages").glob("*.yml")):
        page = yaml.safe_load(path.read_text(encoding="utf-8"))
        for section in page["sections"]:
            for item in section["items"]:
                unknown = [k for k in item.get("papers", []) if k not in by_key]
                if unknown:
                    sys.exit(f"{path.name}: not in papers.bib: {unknown}")
                item["papers"] = [by_key[k] for k in item.get("papers", [])]
        write(f"/{path.stem}/", "sections.html", title=page["title"], page=page)
    papers["theses"] = yaml.safe_load((CONTENT / "theses.yml").read_text(encoding="utf-8"))
    write("/publications/", "publications.html", title="Publications", papers=papers, stats=stats)

    music = yaml.safe_load((CONTENT / "music.yml").read_text(encoding="utf-8"))
    music["releases"].sort(key=lambda r: r["date"], reverse=True)
    write("/music/", "music.html", title=music["title"], music=music)

    years = defaultdict(list)
    for p in posts:
        years[p["date"].year].append(p)
    cats = Counter(c for p in posts for c in p["categories"])
    write("/blog/", "blog.html", title="Blog", years=years, cats=cats, current=None)
    for cat in cats:
        sub = defaultdict(list)
        for p in posts:
            if cat in p["categories"]:
                sub[p["date"].year].append(p)
        write(f"/blog/{slugify(cat)}/", "blog.html", title=f"Blog: {cat}", years=sub, cats=cats, current=cat)
    for i, p in enumerate(posts):
        # Posts keep the addresses they had on the WordPress site.
        write(f"/{p['slug']}/", "post.html", title=p["title"], post=p,
              newer=posts[i - 1] if i else None, older=posts[i + 1] if i + 1 < len(posts) else None)
        if p["old_slug"]:
            write(f"/{p['old_slug']}/", "redirect.html", target=f"/{p['slug']}/")
    for old, new in (site.get("redirects") or {}).items():
        write(old, "redirect.html", target=new)
    write("/404.html", "404.html", title="Page not found")

    (OUT / "feed.xml").write_text(env.get_template("feed.xml").render(posts=posts[:20]), encoding="utf-8")
    (OUT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"<url><loc>{site['url']}{quote(u)}</loc></url>\n" for u in urls) + "</urlset>\n", encoding="utf-8")
    (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {site['url']}/sitemap.xml\n")

    print(f"{len(urls)} pages, {len(posts)} posts, " + ", ".join(f"{len(g)} {k}" for k, g in papers.items()))
    if missing.paths:
        print(f"{len(missing.paths)} old uploads are not in static/ yet (python build.py --missing lists them)")
        if "--missing" in sys.argv:
            print("\n".join(sorted(missing.paths)))
    bad = check_links(site["url"])
    if bad:
        sys.exit("broken internal links:\n" + "\n".join(f"  {u} ({n} pages)" for u, n in bad.most_common()))


if __name__ == "__main__":
    build()
    if "--serve" in sys.argv:
        from functools import partial
        from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
        print("http://localhost:8000  (Ctrl+C to stop)")
        try:
            ThreadingHTTPServer(("127.0.0.1", 8000), partial(SimpleHTTPRequestHandler, directory=OUT)).serve_forever()
        except KeyboardInterrupt:
            pass

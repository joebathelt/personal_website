#!/usr/bin/env python3
"""Builds the generated parts of the site.

What it does:
  1. With --fetch: reads the public ORCID record, looks up any new DOIs on
     Crossref, and adds them to data/publications.json. Existing entries are
     never changed or removed, so hand corrections stay put.
  2. Always: rewrites the marked regions in the HTML pages:
       publications.html  <!-- PUBLICATIONS:START --> ... <!-- PUBLICATIONS:END -->
       index.html         <!-- LATEST:START --> ... <!-- LATEST:END -->
       cv.html            <!-- TEACHING:START --> ... and <!-- TALKS:START --> ...

Run locally with:  python3 scripts/build.py          (render only)
                   python3 scripts/build.py --fetch  (update from ORCID, then render)

Uses only the Python standard library.
"""
import html
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ORCID_ID = "0000-0001-5195-956X"
ME = "Bathelt, J."
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
PUBS = DATA / "publications.json"
EXTRA = DATA / "extra_publications.json"
UA = "personal-website-publication-sync/1.0"
LATEST_N = 3
# ORCID work types that belong on the publication list (abstracts, posters and datasets are skipped).
KEEP_TYPES = {"journal-article", "preprint", "book-chapter", "book", "review", "conference-paper"}


# ---------------------------------------------------------------- fetching
def get_json(url, accept="application/json"):
    req = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def norm_doi(doi):
    if not doi:
        return None
    doi = doi.strip().lower()
    doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", doi)
    return doi.rstrip("/.") or None


def initials(given):
    parts = re.split(r"[\s\-]+", given or "")
    return " ".join(p[0] + "." for p in parts if p)


# Preprint servers by DOI prefix (Crossref only names the host, e.g. "Center for Open Science").
PREPRINT_SERVERS = {"10.31234/": "PsyArXiv", "10.31219/": "OSF Preprints", "10.1101/": "bioRxiv"}
# Journal extras that ORCID lists as works but that are not papers.
NOT_PAPERS = re.compile(r"^(back |front |inside )?cover( image)?\b", re.I)


def crossref_entry(doi):
    msg = get_json("https://api.crossref.org/works/" + urllib.parse.quote(doi))["message"]
    names = []
    for a in msg.get("author", []):
        if "family" in a:
            family = " ".join(a["family"].split())
            names.append(f"{family}, {initials(a.get('given', ''))}".strip().rstrip(","))
        elif "name" in a:
            names.append(a["name"])
    if len(names) > 1:
        authors = ", ".join(names[:-1]) + ", & " + names[-1]
    else:
        authors = names[0] if names else ""
    year = None
    for key in ("published-print", "published-online", "issued", "created"):
        dp = msg.get(key, {}).get("date-parts")
        if dp and dp[0] and dp[0][0]:
            year = int(dp[0][0])
            break
    vol, issue, page = msg.get("volume"), msg.get("issue"), msg.get("page")
    details = ""
    if vol:
        details = vol + (f"({issue})" if issue else "")
    if page:
        details = (details + ", " if details else "") + page.replace("-", "–")
    title = " ".join((msg.get("title") or [""])[0].split())
    venue = (msg.get("container-title") or [""])[0]
    kind = "preprint" if msg.get("type") == "posted-content" else "article"
    for prefix, server in PREPRINT_SERVERS.items():
        if kind == "preprint" and doi.startswith(prefix):
            venue = server
    if kind == "preprint" and not venue:
        venue = (msg.get("institution") or [{}])[0].get("name", "") or msg.get("publisher", "")
    return {"authors": authors, "year": year, "title": title, "venue": venue,
            "details": details, "doi": doi, "type": kind, "source": "orcid"}


def orcid_works():
    data = get_json(f"https://pub.orcid.org/v3.0/{ORCID_ID}/works")
    works = []
    for group in data.get("group", []):
        summary = group["work-summary"][0]
        doi = None
        for ext in (group.get("external-ids") or {}).get("external-id", []):
            if ext.get("external-id-type") == "doi":
                doi = norm_doi(ext.get("external-id-value"))
                break
        title = ((summary.get("title") or {}).get("title") or {}).get("value", "")
        year = (((summary.get("publication-date") or {}).get("year")) or {}).get("value")
        venue = (summary.get("journal-title") or {}).get("value", "")
        works.append({"doi": doi, "title": title, "year": int(year) if year else None,
                      "venue": venue, "type": summary.get("type", "")})
    return works


def title_key(t):
    return re.sub(r"[^a-z0-9]", "", (t or "").lower())[:60]


def fetch(pubs):
    known_dois = {norm_doi(p.get("doi")) for p in pubs if p.get("doi")}
    known_titles = {title_key(p["title"]) for p in pubs}
    added = []
    for w in orcid_works():
        if w["type"] not in KEEP_TYPES:
            continue
        if w["doi"] and w["doi"] in known_dois:
            continue
        if title_key(w["title"]) in known_titles:
            continue
        if w["doi"]:
            try:
                entry = crossref_entry(w["doi"])
            except (urllib.error.URLError, KeyError, ValueError) as e:
                print(f"Crossref lookup failed for {w['doi']}: {e}", file=sys.stderr)
                entry = None
        else:
            entry = None
        if entry is None:
            if not w["title"] or not w["year"]:
                continue
            entry = {"authors": "", "year": w["year"], "title": w["title"], "venue": w["venue"],
                     "details": "", "doi": w["doi"], "source": "orcid",
                     "type": "preprint" if w["type"] == "preprint" else "article"}
        if not entry.get("year") or NOT_PAPERS.match(entry["title"]):
            continue
        added.append(entry)
        known_dois.add(entry.get("doi"))
        known_titles.add(title_key(entry["title"]))
    if added:
        print(f"Added {len(added)} new publication(s) from ORCID:")
        for a in added:
            print(f"  {a['year']}  {a['title']}")
    else:
        print("No new publications on ORCID.")
    return added + pubs


# ---------------------------------------------------------------- rendering
def esc(s):
    return html.escape(s or "", quote=True)


def fmt_authors(a):
    a = esc(a)
    return a.replace(esc(ME), f"<b>{esc(ME)}</b>")


def pub_url(p):
    if p.get("doi"):
        return "https://doi.org/" + p["doi"]
    return p.get("url")


def render_pub(p, li_indent="      ", show_year=True):
    url = pub_url(p)
    title = esc(p["title"])
    title_html = f'<a class="pub-title" href="{esc(url)}">{title}</a>' if url else f'<span class="pub-title">{title}</span>'
    meta = []
    if p.get("authors"):
        meta.append(fmt_authors(p["authors"]))
    venue = f"<i>{esc(p['venue'])}</i>" if p.get("venue") else ""
    if p.get("details"):
        venue += (", " if venue else "") + esc(p["details"])
    if venue:
        meta.append(venue)
    tag = ' <span class="pub-tag">Preprint</span>' if p.get("type") == "preprint" else ""
    i = li_indent
    return (f'{i}<li class="pub">\n'
            + (f'{i}  <p class="pub-year">{p["year"]}</p>\n' if show_year else "") +
            f'{i}  <div class="pub-body">\n'
            f'{i}    {title_html}{tag}\n'
            f'{i}    <p class="pub-meta">{" · ".join(meta)}</p>\n'
            f'{i}  </div>\n'
            f'{i}</li>')


def sorted_pubs(pubs):
    # Newest year first; within a year, keep the order in the data file.
    return [p for _, p in sorted(enumerate(pubs), key=lambda ip: (-ip[1]["year"], ip[0]))]


TYPE_LABELS = {"article": "Journal article", "preprint": "Preprint", "chapter": "Book chapter"}
ICONS = {
    # simple line icons, 24x24
    "article": '<path d="M7 3h7l4 4v14H7z"/><path d="M14 3v4h4"/><path d="M10 11h5M10 14h5M10 17h3"/>',
    "preprint": '<path d="M7 3h7l4 4v14H7z" stroke-dasharray="3 2"/><path d="M14 3v4h4"/><path d="M10 12h5M10 15h5"/>',
    "chapter": '<path d="M3 5.5C5.5 4.5 9 4.5 12 6.5c3-2 6.5-2 9-1V19c-2.5-1-6-1-9 1-3-2-6.5-2-9-1z"/><path d="M12 6.5V20"/>',
}


def render_row(p):
    kind = p.get("type") if p.get("type") in TYPE_LABELS else "article"
    url = pub_url(p)
    title = esc(p["title"])
    title_html = f'<a href="{esc(url)}">{title}</a>' if url else title
    parts = []
    if p.get("authors"):
        parts.append(fmt_authors(p["authors"]))
    parts.append(f"“{title_html}”")
    if p.get("venue"):
        parts.append(f"<i>{esc(p['venue'])}</i>")
    if p.get("details"):
        parts.append(esc(p["details"]))
    cite = ", ".join(parts) + "."
    badge = ""
    if p.get("doi"):
        badge = (f'<span class="__dimensions_badge_embed__" data-doi="{esc(p["doi"])}" '
                 'data-style="small_circle" data-legend="never" data-hide-zero-citations="true"></span>')
    return (f'    <li class="pub-row">\n'
            f'      <svg class="pub-icon" width="28" height="28" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">{ICONS[kind]}</svg>\n'
            f'      <span class="pub-type">{TYPE_LABELS[kind]}</span>\n'
            f'      <span class="pub-year">{p["year"]}</span>\n'
            f'      <p class="pub-cite">{cite}</p>\n'
            f'      <span class="pub-badge">{badge}</span>\n'
            f'    </li>')


def render_all(pubs):
    rows = "\n".join(render_row(p) for p in sorted_pubs(pubs))
    return (f'<ul class="pub-table">\n{rows}\n</ul>\n'
            '<script async src="https://badge.dimensions.ai/badge.js" charset="utf-8"></script>')


def render_latest(pubs):
    articles = [p for p in sorted_pubs(pubs) if p.get("type") != "preprint"][:LATEST_N]
    return '<ul class="pubs">\n' + "\n".join(render_pub(p, "  ") for p in articles) + "\n</ul>"


def read_rows(path, ncols):
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        cells = [c.strip() for c in line.split("|")]
        cells += [""] * (ncols - len(cells))
        rows.append(cells[:ncols])
    return rows


def render_teaching():
    rows = read_rows(DATA / "teaching.txt", 4)
    body = "\n".join(
        f"      <tr><td>{esc(c)}</td><td>{esc(l)}</td><td>{esc(r)}</td><td>{esc(s)}</td></tr>"
        for c, l, r, s in rows)
    return ('<div class="table-box">\n  <table>\n'
            '    <thead><tr><th scope="col">Course</th><th scope="col">Level</th>'
            '<th scope="col">Role</th><th scope="col">Since</th></tr></thead>\n'
            f'    <tbody>\n{body}\n    </tbody>\n  </table>\n</div>')


def render_talks():
    rows = read_rows(DATA / "talks.txt", 4)
    items = "\n".join(
        f'  <li><span class="when">{esc(y)} · {esc(t)}</span>'
        f'<span class="what">“{esc(title)}”, {esc(ev)}</span></li>'
        for y, t, title, ev in rows)
    return f'<ul class="timeline">\n{items}\n</ul>'


def replace_region(path, name, content):
    text = path.read_text(encoding="utf-8")
    pattern = re.compile(rf"(<!-- {name}:START -->)(.*?)(<!-- {name}:END -->)", re.S)
    if not pattern.search(text):
        raise SystemExit(f"Markers for {name} not found in {path.name}")
    new = pattern.sub(lambda m: m.group(1) + "\n" + content + "\n" + m.group(3), text)
    if new != text:
        path.write_text(new, encoding="utf-8")
        print(f"Updated {path.name} ({name})")


def main():
    pubs = json.loads(PUBS.read_text(encoding="utf-8"))
    if "--fetch" in sys.argv:
        try:
            pubs = fetch(pubs)
            PUBS.write_text(json.dumps(pubs, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        except (urllib.error.URLError, TimeoutError, KeyError, ValueError) as e:
            print(f"ORCID update skipped: {e}", file=sys.stderr)
    extra = json.loads(EXTRA.read_text(encoding="utf-8")) if EXTRA.exists() else []
    # A preprint listed by hand drops out once the published version is in the list.
    pub_titles = {title_key(p["title"]) for p in pubs}
    # Entries marked "hidden" stay in the data file (so the weekly sync won't re-add them) but are not shown.
    shown = [p for p in pubs if not p.get("hidden")] + [p for p in extra if title_key(p["title"]) not in pub_titles]
    replace_region(ROOT / "publications.html", "PUBLICATIONS", render_all(shown))
    replace_region(ROOT / "index.html", "LATEST", render_latest(shown))
    replace_region(ROOT / "cv.html", "TEACHING", render_teaching())
    replace_region(ROOT / "cv.html", "TALKS", render_talks())


if __name__ == "__main__":
    main()

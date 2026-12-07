# joebathelt.com

Static site served by GitHub Pages from `master`. No build tools needed.

## Pages
`index.html`, `research.html`, `publications.html`, `cv.html`, `contact.html`. Shared styles are in `assets/css/site.css`.

## Things that update themselves
- **Publications.** Every Monday the "Update publications" GitHub Action reads the public ORCID record (0000-0001-5195-956X), looks up new DOIs on Crossref, adds them to `data/publications.json`, and rebuilds the publication list and the "Latest papers" on the home page. It never changes or removes existing entries, so corrections made by hand in `data/publications.json` stay. You can also run it any time from the Actions tab ("Run workflow").
- **Preprints** that are not on ORCID go in `data/extra_publications.json`. One drops off automatically once a paper with the same title appears.

## Editing lists by hand
- Talks: `data/talks.txt`, one per line: `year | type | title | event and place`.
- Current teaching: `data/teaching.txt`, one per line: `course | level | role | since`.

After editing, either push and let the Action rebuild the pages, or run `python3 scripts/build.py` locally.

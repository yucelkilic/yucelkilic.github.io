# yucelkilic.github.io

Personal academic site of Yücel Kılıç: https://yucelkilic.github.io

There is no theme. `build.py` turns the content files into plain HTML.

## Preview

    python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # once
    .venv/bin/python build.py --serve                                    # http://localhost:8000

Every push to `master` publishes the site with GitHub Actions.

## What to edit

| What | File |
|---|---|
| Home page text | `content/home.md` |
| Menu, contact details, address | `content/site.yml` |
| Curriculum, research, teaching, outreach, service | `content/pages/*.yml` |
| Theses (shown on the Publications page) | `content/theses.yml` |
| Papers and talks that NASA/ADS does not have | `content/papers.bib` |
| Profile photo | `static/img/profile.jpg` |

## New blog post

`content/posts/2027-01-15-title.md`:

    ---
    title: "Title"
    date: 2027-01-15
    lang: en
    categories: ["Gökbilim/Astronomy"]
    ---
    Text in Markdown...

Use `lang: tr` for a post in Turkish.

## Publications

GitHub Actions refreshes the list from NASA/ADS every Monday (`update_papers.py` writes `content/ads.bib` and
`content/ads.json`). To turn this on:

1. Get a free token at https://ui.adsabs.harvard.edu/user/settings/token
2. Save it on GitHub as `ADS_TOKEN` under *Settings > Secrets and variables > Actions*.
3. Start the first update with *Actions > Build and deploy > Run workflow*.

The search is the ORCID query `ads_query` in `content/site.yml`. If a paper is missing, claim it with ORCID in ADS.

## Files of the old blog

Old images go under `static/` with their original paths (`static/wp-content/uploads/...`, `static/yamcinin_gucu/...`)
and then appear in the posts. `python build.py --missing` lists the ones still missing.
Database dumps and WordPress backups must **not** be added to this repository.

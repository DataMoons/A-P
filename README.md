# A&P Wiki (site)

The public study site built from the A&P Obsidian vault, with [Quartz](https://quartz.jzhao.xyz) and its [GitHub Action](https://quartz.jzhao.xyz/github-action). Published chapters so far: **1, 2, 3, 11, 12, 13, 14, and 15**.

## What's in this repository

| Path | What it is |
|---|---|
| `content/` | The site's pages. **Generated** by `scripts/build_content.py`; don't edit by hand. |
| `site-extra/` | Hand-written pages copied into `content/` (study pages written in our own words). |
| `scripts/build_content.py` | Copies chapters from the vault, with the rules below. |
| `scripts/quiz-template.html` | The quiz page; the build fills in each chapter's terms. |
| `scripts/search-aliases.json` | Abbreviations (ACh, NMJ) and typed-out ion forms (Na+/K+ pump) for search. The build adds a "Search terms" line to the top of each listed page. |
| `quartz/static/quiz/` | Generated quiz pages (served at `/static/quiz/chNN`). |
| `quartz.config.yaml` | Quartz settings (extends Quartz's defaults). |
| `quartz/styles/custom.scss` | Styles for the home page. |
| `.github/workflows/deploy.yml` | Builds on every PR; deploys to GitHub Pages from `main` once Pages is turned on. |

## What the copy script publishes and leaves out

- **Published:** concept, structure, and comparison pages whose `chapter:` is listed; a term list and quiz built from the chapter's flashcards (term names with definitions written for the wiki); the pages in `site-extra/`.
- **Never published:** the condensed textbook chapters in `chapters/` and any page with `private: true`, even if it has a `chapter:` property.
- **Left out:** source notes (`sources/`, `src-*`), the vault's `study/` pages (they quote instructor materials), every embedded file (scanned textbook figures), and vault bookkeeping (`checked`, `sources`, review notes).
- **Rewritten:** `(from: [[src-ch13-p497-506]])` becomes `(Textbook, pp. 497–506)`; each **Diagrams** entry becomes a pointer such as "See textbook Figure 13.5, p. 498"; links to unpublished pages become plain text.

## Updating the site

```sh
# from the repository root; the vault is read, never written
python3 scripts/build_content.py "/path/to/A&P/wiki" --chapters 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15
git add -A && git commit -m "Update site content"
```

To preview locally, check out [Quartz](https://github.com/jackyzha0/quartz) (5.4 or later), copy `quartz.config.yaml` and `quartz/static/quiz/` into it, then run `npx quartz build --serve -d /path/to/a-p/content`.

## Going live

GitHub Pages on a free account needs the repository to be public. When it is:

1. Settings → Pages → Source: **GitHub Actions**.
2. Settings → Secrets and variables → Actions → Variables: add `PAGES_ENABLED` = `true`.
3. Re-run the workflow on `main` (or push). The site appears at <https://datamoons.github.io/A-P/>.

Pages are study notes, not medical advice.

# Digital Preservation Toolkit website

Source for **[digipres.guide](https://digipres.guide)**, the website for *Digital Preservation Toolkit for Organizations with Limited Resources*. The toolkit is being published by CLIR in its Pocket Burgundy series, and CLIR will produce the official PDF.

The website presents the same content in a form people can use while they work. A pathfinder asks what you're working with and what you can put toward it, then shows the steps, tools, and toolkit sections that matter most for your situation. The full toolkit is always one click away. It's organized in four phases:

- **LEARN:** understanding digital preservation concepts and risks
- **READY:** organizational development and preparation
- **CURATE:** first preservation actions
- **PRESERVE:** long-term preservation practices

> **Status:** in development. A placeholder site is in place; content arrives in January 2027. We expect to launch the week of February 15, 2027.

## What's here

| Path | What it is |
| --- | --- |
| [`planning/project-plan.md`](planning/project-plan.md) | The project plan: decisions, schedule, roles, risks, and open questions |
| [`planning/path-data-template.xlsx`](planning/path-data-template.xlsx) | A blank template for the pathfinder's data: situations, levels, steps, tools, and storage options |
| [`planning/path-data-draft.xlsx`](planning/path-data-draft.xlsx) | The same template, pre-filled from the November 10 draft so the team can review it |
| [`concepts/site-concepts.html`](concepts/site-concepts.html) | The three design concepts the team chose between. We chose Concept C, "Start Where You Are." |
| `content/` | The site's pages, in Markdown. Section pages are placeholders until the manuscript is imported. |
| `content/start/` | The pathfinder. Its pages are generated from `data/paths.yaml`, one per situation and resource level. |
| `data/` | Generated from the path data sheet and the manuscript (section list and glossary). Don't edit by hand. |
| [`scripts/convert_path_data.py`](scripts/convert_path_data.py) | Converts the path data sheet (.xlsx) into the files in `data/` and checks every reference |
| [`scripts/import_manuscript.py`](scripts/import_manuscript.py) | Imports the manuscript (.docx) into one page per section, in `private/` until launch. Needs pandoc. |
| [`scripts/import_glossary.py`](scripts/import_glossary.py) | Imports the glossary appendix from a manuscript draft (.docx) into `data/glossary.yaml`. Needs pandoc. |
| `layouts/`, `assets/` | Hugo templates, the stylesheet (`assets/css/main.css`, with every color and font as a token at the top), and small hand-written scripts in `assets/js/`: the pathfinder, checklists, glossary panel, tooltips for glossary terms and citations, tools filters, search, and feedback form |
| `static/` | Files served as-is: the favicon and CLIR's official brandmark (`static/images/`, which must not be altered) |
| [`CONTENT-LICENSE.md`](CONTENT-LICENSE.md) | The content license (CC BY-NC 4.0) and what it doesn't cover |
| `hugo.toml` | Site settings: the `launched` switch, CLIR's PDF link, the feedback form's Google Form IDs, and which paths to show |

Manuscript drafts are kept in `content-drafts/`, and their imported text in `private/`. Git ignores both folders, so the toolkit text isn't published in this repository until launch.

## How the site will work

- **[Hugo](https://gohugo.io/)** builds the static site. GitHub Actions uses one pinned version of Hugo, and the site is published on GitHub Pages.
- **Content** is plain Markdown, one page per toolkit section, imported from the manuscript with pandoc.
- **Path data** is edited by the team in a Google Sheet. A converter turns it into YAML files in `data/`, and the build fails if a path points to a section, tool, or level that doesn't exist.
- **Search** uses [Pagefind](https://pagefind.app/), at `/search/`, with our own small results page.
- **Checklists:** the import turns the manuscript's checklists (a "**Checklist: …**" paragraph followed by bullets, or quoted ☐ items) into checklists that readers can tick off. Sections with no checklist in the manuscript can get a distilled one from `content-drafts/distilled-checklists.md` (see [Importing the manuscript](#importing-the-manuscript)). Progress is saved in the reader's own browser, never sent anywhere. `/checklists/` gathers every checklist on one printable worksheet.
- **Glossary:** the first use of each glossary term in a section links to its definition. Hovering or focusing the link shows a short definition in a tooltip (Escape hides it); selecting it opens the full entry in a searchable side panel. The full glossary is at `/glossary/`, where each term has an anchor (`/glossary/#checksum`) and a button to copy its link.
- **Citations and notes:** author-date citations in the text, like "(DPC 2023b)", link to their entry on the References page, and hovering or focusing one shows the full reference. Footnotes are listed together under Notes at the end of each phase page.
- **Further Reading:** the "Further Reading with Annotations" list at the end of each phase is gathered into one `/further-reading/` page: the resources only (annotations dropped), duplicates removed, sorted A to Z. It is separate from the References page, which lists only the works cited in the text.
- **Tools** at `/tools/` can be filtered by task, platform, and cost. Each tool lists the toolkit sections whose path steps name it.
- **Feedback** at `/feedback/` posts to a Google Form held by APTrust (see below).
- **JavaScript** is a small amount of hand-written code, with no frameworks or libraries. Every pathfinder result is also a static page at `/start/<situation>/<level>/`, so the site works without JavaScript.
- **Accessibility** target: WCAG 2.2 AA.
- **Analytics:** Matomo (`assets/js/analytics.js`), without cookies, honoring Do Not Track, and never recording query strings such as search terms. The other scripts send Matomo events (pathfinder answers, glossary terms opened, checklist ticks, tool filters, searches, feedback sent) with fixed values only; the list is under Analytics in the project plan. Only production builds of the public site load it, not `hugo server` or private previews. IP anonymization and log retention are set in Matomo itself.

## Updating the pathfinder

The team edits the path data in a Google Sheet. To publish changes:

1. In Google Sheets, choose **File → Download → Microsoft Excel (.xlsx)**.
2. From the repository root, run:

   ```bash
   python3 scripts/convert_path_data.py ~/Downloads/path-data.xlsx
   ```

   If anything in the sheet doesn't match (for example, a step names a tool that isn't on the Tools tab), it lists each problem by tab and row and changes nothing. Fix those in the sheet and download again.
3. Commit the changed files in `data/` and push.

Toolkit sections are the exception: their IDs come from the manuscript's headings (for example `ready/policies-and-policy-frameworks`), not the sheet. The manuscript import writes them to `data/sections.yaml` and keeps the "coming soon" placeholder pages in step. A step whose section isn't in that list is an error. The sheet's Sections tab is only a copy that feeds the Steps dropdown; the converter says when it needs updating.

## Importing the manuscript

The toolkit text is imported from the manuscript, but it stays private until launch:

```bash
python3 scripts/import_manuscript.py content-drafts/<draft>.docx
hugo server --config hugo.toml,hugo.private.toml
```

The first command writes one page per section to `private/`, which git ignores, plus a combined Further Reading page. The second previews the full site locally, with a red "Private preview" banner. The public build never includes `private/`. At launch, run the import with `--out content` to write the pages into the site itself.

The import reports how many annotation paragraphs and duplicate entries it dropped from the further-reading lists, so you can check them, and lists any in-text citation it couldn't match to an entry in References. A running `hugo server` picks up a re-import without a restart.

Figures are saved as `fig-<key>.png`, where the key comes from the image's contents, so a figure that changes between drafts gets a new address and browsers never show a stale copy. Their alt text lives in `content-drafts/figure-alt.md` (git-ignored): a `## <key>` line followed by the text. The import warns about any figure without alt text and shows its key and caption.

Checklists the authors haven't written yet can be drafted in `content-drafts/distilled-checklists.md` (git-ignored, like the drafts): a `## <page id>` line (for example `## curate/storage`) followed by a `**Checklist: Title**` paragraph and bullets. The import adds each one to its page, and skips it once the manuscript has its own checklist for that page.

## Updating the glossary

The glossary comes from the manuscript's glossary appendix. When a new draft arrives, run:

```bash
python3 scripts/import_glossary.py content-drafts/<new-draft>.docx
```

Then commit `data/glossary.yaml`. Each term is a Heading 1 in the manuscript, with one Heading 2 per source ("DPC Glossary", "SAA Dictionary", or "FADGI Glossary").

## Building and previewing

Every push to `main` builds the site and deploys it to GitHub Pages ([`.github/workflows/deploy.yml`](.github/workflows/deploy.yml)). Pull requests run the same build without deploying, so mistakes show up before they merge.

The Hugo and Pagefind versions are pinned in the workflow. To preview locally, install the same Hugo version (see `HUGO_VERSION` in the workflow; `hugo.toml` refuses anything older), then run this from the repository root:

```bash
hugo server
```

Then open <http://localhost:1313/>. Search only works in a full build:

```bash
hugo build && pagefind --site public
```

Until launch, `launched = false` in `hugo.toml` puts a preview banner on every page and tells search engines not to index the site. Set it to `true` on launch day.

Other settings in `hugo.toml` `[params]`:

- `clir.pdf` and `clir.doi`: CLIR's PDF and DOI. Empty until CLIR publishes; once set, every page links to them.
- `matomo.url` and `matomo.siteId`: the Matomo server and site. Empty `url` turns analytics off.
- `feedback`: the Google Form behind the feedback page. `action` is the form's `formResponse` address, and `page`, `message`, and `email` are its question IDs (`entry.123…`). While `action` is empty, the feedback page says the form isn't open yet.

## Feedback

Once the site is live, use the "Send feedback" link at the bottom of any page. You don't need a GitHub account. Team members can also open an issue in this repository.

## Credits and license

The toolkit is written by a team of digital preservation practitioners. The site is built and maintained by APTrust.

**Code:** the site's templates, styles, scripts, and build workflow (`layouts/`, `assets/`, `scripts/`, `.github/`, and the Hugo configuration) are licensed under the [GNU General Public License v3.0 or later](LICENSE).

**Content:** the toolkit text, glossary, and pathfinder data (`content/`, `data/`, `planning/`, and `concepts/`) are licensed under [Creative Commons Attribution-NonCommercial 4.0 International (CC BY-NC 4.0)](https://creativecommons.org/licenses/by-nc/4.0/); see [CONTENT-LICENSE.md](CONTENT-LICENSE.md). Glossary definitions are quoted from the DPC, SAA, and FADGI, which keep their own terms.

**CLIR brandmark:** `static/images/clir-brandmark.svg` (two-color, for light mode) and `clir-brandmark-white.svg` (reversed, for dark mode) are CLIR's official files from the [CLIR brandmark page](https://www.clir.org/about-us/clir-brandmark/), shown in the footer. They belong to CLIR and are covered by neither license. CLIR's brand guidelines forbid altering them: don't edit, recolor, crop, or stretch them.

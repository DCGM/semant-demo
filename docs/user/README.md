# User manual: authoring contract

The Markdown files in this directory are the application's built-in **Help** (#382, #875). The
frontend bundles them at build time, so Help always matches the build's commit and works
without signing in, the server or AI. This file is the author index and the contract; it is not
part of Help. Writing and updating the manual (what to write, evidence, release review) is #878.

Code: `semant_demo_frontend/src/features/help/` (`manual.ts` holds the contract below,
`HelpPage.vue` the page, `helpLinks.ts` the pages' contextual links).

## Articles

One article per file, `<id>.md`. The **article id** is the file name without `.md`: lowercase
letters and digits in words joined by `-`. It is the article's address in the application,
`#/help/<id>`, so do not rename a published article without keeping its old id as an alias.

```markdown
---
group: Find and read sources
order: 20
sources:
  - docs/EXPLORATION.md
  - semant_demo_frontend/src/features/search/SearchPage.vue
---

# Search documents

Text of the article ...
```

- **Front matter** (required, first in the file). It holds only what Help needs to list the
  article, plus optional source pointers. Only `key: value`, `key: [a, b]` and a `key:` followed
  by `  - item` lines are accepted, with these keys:
  - `group` (required): the navigation group the article is listed under.
  - `order` (required): a whole number, unique in the manual. Articles are listed in this order;
    a group's articles must have consecutive orders, and groups appear in the order of their
    first article. Leave gaps (10, 20, ...) for later articles.
  - `aliases` (when renaming): former ids of the article; `#/help/<alias>` opens it under its
    current id.
  - `sources` (optional): a few **author-only** pointers, such as the canonical guide and the
    main UI file the article describes, to help find the articles a change affects (#878). Not
    an exhaustive mapping; never shown or searched. The checks only require that they exist.
- **Title.** The article starts with exactly one level-1 heading, its title in navigation and
  search. The title can change freely: links use the id.
- **Sections.** Level-2 and level-3 headings divide the article. Every heading, the title
  included, has GitHub's heading id (lowercase, punctuation removed, spaces as `-`, `-1`,
  `-2`... for repeats), so a link works the same on GitHub, in `make check-docs` and in Help.
  Changing a heading's text changes its id: update the links to it (the checks below find
  them). To keep those readers in agreement, headings are written with `#` at the top level of
  the article (not underlined, not in a list or quote) and hold only plain text and `code`, no
  emphasis, escapes, links or HTML. Shared cases:
  [heading_ids.json](../../semant_demo_backend/tests/fixtures/heading_ids.json).
- **Author notes** are HTML comments, `<!-- ... -->`. They are removed from Help and its search.
  Any other raw HTML is refused.

## Links

- To another article: `[Search documents](search.md)`; to its section:
  `[Filter the results](search.md#filter-the-results)`; to a section of the same article:
  `[Filter the results](#filter-the-results)`. Only articles in this directory; Help must be
  self-contained, so do not link developer documents.
- Outside Help: `https://`, `http://` and `mailto:` links, opened in a new tab.
- Anything else is refused.

Pages link to Help through `HELP_TOPICS` in `helpLinks.ts` (article id and optional section).

## Images

An image is named, not a file path: `![What the image shows](image:search-results)`. The
reference is the declaration: its id (lowercase words joined by `-`) names the image, its text is
the required alt text, which should say what the reader needs from the image. Add images only
where they clarify a task.

The image files are not committed (#877). Each id has a capture scenario in
[`semant_demo_frontend/test/manual/screenshots.spec.ts`](../../semant_demo_frontend/test/manual/screenshots.spec.ts):
it opens the seeded synthetic instance (fake AI providers) at a fixed 1000×800 window and
returns where the image ends. Every deployment captures the referenced images for the commit
it deploys and packages them as `help/images/<id>.png`; the image build fails when one is
missing, changed or captured for another commit, and never falls back to older images. A
scenario must leave the seeded data as it found it, and describe what the article says.

To add an image, reference it in an article, add its scenario and look at the result:

```sh
make manual-images            # fresh seeded instance (Docker), as deployment does
make e2e-dev-manual-images    # or against the running fast loop (make e2e-dev-start)
```

Both write `semant_demo_frontend/public/help/images/` (ignored by Git), which `make dev-frontend`
and local builds show in Help. They are for developing scenarios, not a deployment step.

## Checks

```sh
make check-manual   # the Help contract: front matter, titles, ids, order, links, sections, image names,
                    # and the screenshot bundle checks of packaging
make check-docs     # relative links and #fragments of all Markdown, this directory included
```

`make check-manual` runs `semant_demo_frontend/test/unit/helpManual.spec.ts`, which reads this
directory as the build does; it needs `make setup` but no Docker or generated images. A change
here is frontend input, so CI runs the frontend checks and browser tests for it, not only the
documentation checks ([change-aware CI](../DEVELOPMENT.md#change-aware-ci-and-the-ci-result-gate)).
To see an edited article in `make dev-frontend`, restart it: the dev server reads the manual
when it starts.

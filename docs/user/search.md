---
group: Find and read sources
order: 30
sources:
  - docs/EXPLORATION.md
  - semant_demo_frontend/src/features/search/SearchPage.vue
  - semant_demo_frontend/test/e2e/searchExplore.spec.ts
---

# Find sources

Use **Document search** to find promising material, then open the source before deciding
what it supports. You can search public documents without signing in. To gather your
findings into a research collection, [sign in and create a collection](collections.md).

## Start with a question or a few useful words

1. Open **Document search** from the main navigation.
2. Enter a name, phrase or short description of what you want to find. For example, try a
   place name first, then a more specific question about events there.
3. Press **Enter** or the **Search** button. Changes to the query and filter form take effect
   only when you apply them; the page tells you when changes are waiting.
4. Read several results. **Show full text** expands a passage on a narrow screen.
5. Use the book button, **View in document**, on a passage to read it in context, or open a document's title.

Search combines words and meaning. It can find related passages that do not contain your
exact wording. The highlighted words show word matches; they do not explain every reason
a passage was retrieved. A result without a highlighted word may still be useful, but its
relevance needs your judgment.

Historical spelling, word endings and OCR errors can hide useful evidence. Try alternative
spellings and a broader description, and compare what each search finds. A failed search is
not proof that an event or expression is absent from the sources.

## Choose Documents or Passages

| View | Use it when | What a result represents |
| --- | --- | --- |
| **Documents** | You want to identify books, letters or periodicals worth reading. | One source document, with its bibliographic details and, for a text query, a relevant passage when available. Matches in the title, author or publisher appear before documents found through their text. |
| **Passages** | You want to compare particular statements or find material to save. | One passage of text. Several passages can come from the same document. |

To browse by filters alone, leave the query empty and use **Documents**. These results are
ordered by publication year, oldest first, with undated documents last. **Passages** needs
a text query.

**Load more documents** or **Load more passages** shows more of the current results. Read
the coverage message above them: a limited ranking is not a list of every relevant source.
If the page asks you to narrow a large result set, add filters or make the question more
specific.

## Filter the results

Open **Search filters** beside the query. The available choices depend on the corpus. The
form can offer publication year, passage language and classifications such as style or
subject. Classifications help you explore; inspect the text before relying on them as
research judgments.

Different filters must all be satisfied. Several values in one filter mean “any of these.”
For example, choosing Czech and German includes either language. After applying the form,
the filter chips show what is active. Removing a chip applies that change immediately.

![Document search for “Lhota” with the chip “Language: Czech” above the passages it found, each showing its source, year and pages.](image:search-filtered-passages)

To find what mentions a person, type at least two letters of the name in **People** and choose
from the list; the field is offered where the corpus has linked people. Life years, the
description and the years of the mentions tell people of the same name apart. The list counts
mentions in the whole corpus, also in documents you cannot open. With several people chosen,
a result mentions at least one of them. The links between names and people were made
automatically, so check the passage before you rely on them.

Results show the people they mention under the text. Select a name to see who it is, open the
person's page or add the person to the filter. In **Documents**, the people you filter by are
listed separately when the document mentions them, because its best passage may not.

Keep these distinctions in mind:

- **Year Range** filters by the source's publication year, not the date of an event it
  mentions.
- **Language** in the search filter form describes a passage. A document's bibliographic
  language can differ, especially in multilingual material.
- **People** in **Passages** keeps passages that mention the person themselves; in
  **Documents** it keeps documents that mention the person anywhere.
- In **Passages**, all passage filters must match that same passage. In **Documents**, a
  different passage may satisfy each filter. A document with Czech text and a separate
  narrative passage can qualify even when the narrative is not in Czech.

## Compare results with Visualizations

Switch to **Visualizations** to see distributions such as publication years, libraries and
languages. First read what the chart says it counts:

- With a text query, charts describe the ranked results of that search. A chart of passages
  may contain several passages from one document.
- Without a text query, **Documents** charts describe all documents matching the filters,
  including documents that are not on the first results page.

Clicking a year, library or document-language bar applies it as a filter and runs a new
search. The chart's data table also offers **Filter** actions. Zooming the timeline only
changes the view. A language bar filters bibliographic **document language**, which is
different from the form's passage-language filter.

Counts describe the available corpus and the selected results, not the frequency of a
phenomenon in history. Read missing-value and coverage notes before comparing groups.

## Search within a collection and return later

Signed-in users can choose **Select a Collection** in Search filters. **Passages** then
searches the passages included in that collection. **Documents** searches its linked
documents and can find text elsewhere in those documents. Opening that extra context does
not add it to the collection.

Without a collection selected, search covers public documents only. Signing in does not
automatically include your private material.

A search URL preserves the query and filters, but **not the selected collection**. Check
the scope after reopening or sharing a link. The query itself is visible in the URL, and
opening the link reruns the search; it does not preserve a fixed set of evidence. To reuse
a recent **Passages** search, click in the search field and choose it from the list, then
check the filter chips. Recent searches are kept in this browser. Use a [collection](collections.md) to keep chosen material for
further work.

If you see no results, check the collection and active filters, then broaden the query
or [adjust the filters](#filter-the-results).
If the page reports that a search or filter failed, use **Try again** or remove the affected
filter; that error does not mean there are no matching sources.

**Try it:** [Find and inspect evidence](cookbook-find-evidence.md).

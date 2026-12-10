---
group: Research cookbooks
order: 100
sources:
  - semant_demo_backend/tests/fixtures/corpus.json
  - semant_demo_frontend/test/e2e/searchExplore.spec.ts
  - semant_demo_frontend/test/e2e/searchContext.spec.ts
  - semant_demo_frontend/test/e2e/documentWorkspace.spec.ts
---

# Cookbook: find and inspect evidence

**Question:** What does a local chronicle say happened in Lhota, and when?

**You will finish with:** two short evidence notes, each tied to its source and context,
and a clear distinction between the dates of the events and the document's publication.

This example uses the fictional **Kronika obce Lhota** from the demonstration corpus.
Its text and scans are practice material, not historical evidence. You need a demonstration
installation containing that document; no account or generated AI answer is needed. In a
regular corpus, follow the same steps with a place or person relevant to your research.
The example's title and wording may not exist there.

## 1. Find material about Lhota

Open **Document search**, enter `Lhota` and press **Enter**. In **Search filters**, choose
**Czech** under **Language**, close the choices and press **Search** to apply the filter.
Leave the collection choice empty so you search public material. Choose **Passages** if
the page is showing Documents.

Look for results whose **Source** is **Kronika obce Lhota**. One begins “Roku 1848…” and
describes Jan Novák's arrival; another begins “Požár v roce 1850…” and describes a fire.
Their position in the results is not important. Use **Load more passages** if offered.
If you cannot find them, check the active filters and whether this installation contains
the demonstration corpus.

## 2. Check the arrival in its source

On the passage beginning “Roku 1848…”, choose the book button, **View in document**, then **Open document**.
Confirm the source title and its publication year, **1851**, in the **Document** panel.
Read the adjacent passage too: it mentions a celebration in Brno and Jan Novák's departure.

If the demonstration scans are available, use **Text and scan** to compare the words with
page 1. On a phone, switch to **Scan**. Keep the document link and note the page alongside
your quotation. Your note should distinguish what the passage states from any conclusion
you draw about the person's journey.

## 3. Check and compare the fire passage

Use the **Search** back link and open the fire passage in the same way. Read it in
context and inspect page 2 when a scan is available. In your own notes, record:

| Passage | Date stated in the text | Source and what remains uncertain |
| --- | --- | --- |
| Jan Novák's arrival | 1848 | *Kronika obce Lhota*, published 1851, page 1. The passage states an arrival; it does not establish the whole journey. |
| Fire in Lhota | 1850 | The same chronicle, page 2. The passage describes damage; another source would be needed to corroborate it. |

These are two passages from **one source**, not two independent accounts. That distinction
matters when you assess the strength of the evidence.

## 4. Check what the charts count

Return to search and open **Visualizations**. Read the heading and coverage message: with
your query present, the charts describe its ranked results. A publication-year chart places
the chronicle under **1851**. It does not count the events under 1848 or 1850.

Switch between **Passages** and **Documents** to compare units. For a view of all documents
matching the filters, clear the query, apply the search and use **Documents**. Your notes
should name the unit and filters whenever you report a count.

You now have a small, checked evidence trail. Continue with
[Build a research collection](cookbook-build-collection.md) to save material for annotation,
or [Find sources](search.md) to refine the investigation.

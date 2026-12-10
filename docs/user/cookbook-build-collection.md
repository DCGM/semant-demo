---
group: Research cookbooks
order: 110
sources:
  - semant_demo_backend/tests/fixtures/corpus.json
  - semant_demo_frontend/src/features/search/SearchPage.vue
  - semant_demo_frontend/src/features/documents/viewer/ReaderToolbar.vue
---

# Cookbook: build a research collection

**Outcome:** a saved collection whose contents you can explain and reopen. You
will first keep one passage, then deliberately expand it to a whole document.

**You need:** an account and the ability to create a collection. This example
uses the synthetic demonstration document **Kronika obce Lhota**. If your
installation has no demonstration corpus, use a short document you can already
find in [Document search](search.md); your passage counts will differ.
No AI step is required.

## 1. Create a place for the investigation

Open **Collections → Create**. Name the collection **Lhota study** and give it
the description “People and events mentioned in the Lhota chronicle.” Choose
**Create**. Use a different name if you already have this practice collection.

## 2. Keep one piece of evidence

Open **Document search**, enter `Jan Novák` and press **Enter**, then choose
**Passages** if needed. Find **Kronika obce Lhota** and the result containing
“Roku 1848” and “Jan Novák”; read it before adding it. If other documents appear,
check the source title on the result.

Clear any earlier selection, then check only that result's selection box.
Confirm that the selection bar shows one item selected. Choose **Lhota study**
under **Select Collection**, then **Add Chunks**. This saves only the passage
represented by the checked result.

Return to **Collections → Lhota study → Documents & tagging**. The document is
listed. Its count under **Usage in collection** should show **1 / 3** in the
unchanged demonstration corpus: one included passage out of three in the
document. The document's presence alone does not mean you included all of it.

## 3. Read more without changing the collection

Open the document title and choose **All chunks**. Read the passages about the
celebration in Brno and the fire. They help you interpret the first passage, but
opening them has not saved them to the collection. Choose **Collection only**
to return to the included passage. This distinction matters when you later
search, annotate or ask a question within the collection.

## 4. Decide to include the whole source

For this investigation, keep the full chronicle. Return to **Document search**
and make sure a passage from this document is checked; the earlier selection
may still be there. Select **Lhota study** and choose **Add Documents**.

Reopen **Documents & tagging** and check **Usage in collection**: it should
now show **3 / 3** for this demonstration document. There should still be one
document entry. Adding the whole document includes its remaining passages; it
does not create another copy of the source.

## 5. Leave and return

Go to another page, then return through **Collections** and open **Lhota study**.
The document and its included passages remain. You can now follow
[Annotate and export](cookbook-annotate-export.md) in this collection.

For a real collaboration, use **Members** to share with a colleague's account.
They can annotate and review alongside you, while you retain control over which
sources belong in the collection. See [sharing and access](collections.md#work-with-someone-else).

If the collection is missing from **Select Collection**, check that you are
signed in and own it. Shared collections permit annotation but do not grant
membership editing. After a partial add, reopen the collection and check its
contents before repeating the operation.

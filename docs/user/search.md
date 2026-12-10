---
group: Find and read sources
order: 20
sources:
  - docs/EXPLORATION.md
  - docs/SEARCH_FILTERS.md
  - semant_demo_frontend/src/features/search/SearchPage.vue
  - semant_demo_frontend/test/e2e/searchExplore.spec.ts
---

# Search documents

**Document search** finds material in the corpus. You can search by the words of a text, by
its meaning, or only by filters such as the publication year. Without signing in you search the
public documents of the corpus.

<!-- Author note: the search page is called Explore in the technical documentation. -->

## Run a search

1. Open **Document search** in the navigation.
2. Type a few words describing what you are looking for into the search field.
3. Press **Enter** or select the search button.

The results come in the order of how well they match. Passages whose text holds the words you
typed show them highlighted. A passage can also be found because its meaning is close to your
query even when it does not contain your exact words.

Your search is part of the page address, so you can bookmark it, share the link or reload the
page, and the same search runs again. A search runs again when you open it, so its results can
change as the corpus changes.

## Documents and passages

The **Documents** and **Passages** switch above the results chooses what each result is:

- **Documents** lists whole documents. With a search text, each document shows its best
  matching passage. Without a search text, it lists every document the filters allow.
- **Passages** lists individual passages: the parts of documents that match your search text.
  Passages need a search text.

## Filter the results

Select the **Search filters** button next to the search field to show the filters, such as the publication
year and the language. Choose values and press **Enter** or select the search button to
apply them.

Applied filters are shown as chips under the search field. Remove a chip to drop its filter, or
select **Clear all** to remove them all. Changes in the filters are not applied until you search:
the page tells you when there are changes you have not applied yet.

## Open a result

Select a result to read it in its document: its text, with the scanned page beside it when a
scan is available. The back link of the document returns you to the same results.

## When there are no results

- Check the spelling, or try fewer or different words.
- Remove some filters: each one narrows the search (see [Filter the results](#filter-the-results)).
- Search in **Documents** instead of **Passages** to include documents that match only by their
  title or other details.

See [Getting started](getting-started.md) for the other things you can do in semANT.

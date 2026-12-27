
# SearchResultChunk

A search hit: the chunk, its document and optional generated summaries. ``text`` is display text (``service.display_text``: hyphenated line breaks joined), not the canonical stored text; span offsets do not apply to it. The document view reads canonical text (``DocumentDetail``).  ``metadata`` holds the chunk\'s stored classifications (``filters.TASK_CLASSES``) that have values: property name -> values, in ``TASK_CLASSES`` order.  ``origin`` is ``\"web\"`` for a web search result that a RAG answer used (#370): not a corpus chunk, so there is no document or chunk window to open; its ids are made up for that answer only.  ``text_joins`` are the offsets in ``text`` (UTF-16 code units, as the browser counts) where a hyphenated line break was joined, in order; empty when none was (#925). The stored text is two words there, as BM25 indexed it, so the browser marks the query\'s words with the words split at these offsets.  ``entities`` are the identities mentioned in the chunk (#996), those the search was filtered by first, then by name. Only passage and document search name them; empty elsewhere.

## Properties

Name | Type
------------ | -------------
`id` | string
`text` | string
`startPageId` | string
`fromPage` | number
`toPage` | number
`document` | string
`title` | string
`endParagraph` | boolean
`language` | string
`order` | number
`layoutStart` | [LayoutStart](LayoutStart.md)
`nerP` | Array&lt;string&gt;
`nerT` | Array&lt;string&gt;
`nerA` | Array&lt;string&gt;
`nerG` | Array&lt;string&gt;
`nerI` | Array&lt;string&gt;
`nerM` | Array&lt;string&gt;
`nerO` | Array&lt;string&gt;
`queryTitle` | string
`querySummary` | string
`summary` | string
`documentObject` | [Document](Document.md)
`metadata` | { [key: string]: Array&lt;string&gt;; }
`origin` | string
`textJoins` | Array&lt;number&gt;
`entities` | [Array&lt;EntityRef&gt;](EntityRef.md)

## Example

```typescript
import type { SearchResultChunk } from ''

// TODO: Update the object below with actual values
const example = {
  "id": null,
  "text": null,
  "startPageId": null,
  "fromPage": null,
  "toPage": null,
  "document": null,
  "title": null,
  "endParagraph": null,
  "language": null,
  "order": null,
  "layoutStart": null,
  "nerP": null,
  "nerT": null,
  "nerA": null,
  "nerG": null,
  "nerI": null,
  "nerM": null,
  "nerO": null,
  "queryTitle": null,
  "querySummary": null,
  "summary": null,
  "documentObject": null,
  "metadata": null,
  "origin": null,
  "textJoins": null,
  "entities": null,
} satisfies SearchResultChunk

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as SearchResultChunk
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)



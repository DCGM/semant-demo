
# TranslationRequest

A text of a document to translate, named only by where it is: from ``start`` in chunk ``chunk_id`` to ``end``, half-open, in UTF-16 code units of that chunk\'s text; ``end`` may run on into the following chunks (ADR 0006, ``documents/selection.py``). ``collection_id``: the collection the document is read through, which limits the text to the chunks linked to it; without one, the document must be public. The server reads the text itself.

## Properties

Name | Type
------------ | -------------
`documentId` | string
`collectionId` | string
`chunkId` | string
`start` | number
`end` | number
`targetLanguage` | string

## Example

```typescript
import type { TranslationRequest } from ''

// TODO: Update the object below with actual values
const example = {
  "documentId": null,
  "collectionId": null,
  "chunkId": null,
  "start": null,
  "end": null,
  "targetLanguage": null,
} satisfies TranslationRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as TranslationRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)



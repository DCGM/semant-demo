
# TranslationResponse

The translation of the requested range. The range is echoed (``document_id`` … ``end``) so a client can tell which source a late answer belongs to; ``chunk_ids`` are the chunks it covers, in document order. ``source_text`` is the text the server read and translated; ``source_language`` the document\'s language from its metadata (None: unknown, left to the model). A translation is generated text, not a replacement of the source.

## Properties

Name | Type
------------ | -------------
`documentId` | string
`collectionId` | string
`chunkId` | string
`start` | number
`end` | number
`chunkIds` | Array&lt;string&gt;
`sourceText` | string
`sourceLanguage` | string
`targetLanguage` | string
`translation` | string

## Example

```typescript
import type { TranslationResponse } from ''

// TODO: Update the object below with actual values
const example = {
  "documentId": null,
  "collectionId": null,
  "chunkId": null,
  "start": null,
  "end": null,
  "chunkIds": null,
  "sourceText": null,
  "sourceLanguage": null,
  "targetLanguage": null,
  "translation": null,
} satisfies TranslationResponse

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as TranslationResponse
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)



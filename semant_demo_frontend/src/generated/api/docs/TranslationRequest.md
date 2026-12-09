
# TranslationRequest

A text to translate, as the calling page shows it to the user: a reader selection, a passage of a search result or of the public document view. The page sends only text the user can already read; this API reads no document. ``source_language_hint``: an ISO 639 code such as a document\'s catalogue language, weak context only (the passage may be in another language or in several).

## Properties

Name | Type
------------ | -------------
`text` | string
`targetLanguage` | string
`sourceLanguageHint` | string

## Example

```typescript
import type { TranslationRequest } from ''

// TODO: Update the object below with actual values
const example = {
  "text": null,
  "targetLanguage": null,
  "sourceLanguageHint": null,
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



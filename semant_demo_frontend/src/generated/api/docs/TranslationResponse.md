
# TranslationResponse

The translation, in ``target_language``: generated text, not a replacement of the source.

## Properties

Name | Type
------------ | -------------
`targetLanguage` | string
`translation` | string

## Example

```typescript
import type { TranslationResponse } from ''

// TODO: Update the object below with actual values
const example = {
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



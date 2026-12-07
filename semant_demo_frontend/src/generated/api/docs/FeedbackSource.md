
# FeedbackSource

A source of the rated answer: a corpus chunk, or a web page (``url``; a longer address is cut to ``MAX_URL_CHARS``, so the rating is kept).

## Properties

Name | Type
------------ | -------------
`chunkId` | string
`origin` | string
`url` | string

## Example

```typescript
import type { FeedbackSource } from ''

// TODO: Update the object below with actual values
const example = {
  "chunkId": null,
  "origin": null,
  "url": null,
} satisfies FeedbackSource

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as FeedbackSource
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)



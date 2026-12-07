
# DocumentRange

The spoken part of a document, as the reader\'s ranges: from ``start`` to ``end`` (UTF-16, from the start of ``chunk_id``; ``end`` may run on into the following chunks), and the orders of the chunks it starts and ends in, so the reader can load them to mark it.

## Properties

Name | Type
------------ | -------------
`chunkId` | string
`order` | number
`start` | number
`end` | number
`endOrder` | number

## Example

```typescript
import type { DocumentRange } from ''

// TODO: Update the object below with actual values
const example = {
  "chunkId": null,
  "order": null,
  "start": null,
  "end": null,
  "endOrder": null,
} satisfies DocumentRange

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as DocumentRange
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)




# DocumentRange

The spoken part of a document: from ``start`` in ``chunk_id`` to ``end`` in ``end_chunk_id`` (UTF-16), as the reader\'s cited ranges; the orders let it load those passages.

## Properties

Name | Type
------------ | -------------
`chunkId` | string
`order` | number
`start` | number
`endChunkId` | string
`endOrder` | number
`end` | number

## Example

```typescript
import type { DocumentRange } from ''

// TODO: Update the object below with actual values
const example = {
  "chunkId": null,
  "order": null,
  "start": null,
  "endChunkId": null,
  "endOrder": null,
  "end": null,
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



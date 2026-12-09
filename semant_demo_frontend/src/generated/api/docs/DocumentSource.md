
# DocumentSource

A range of a document, as the reader gives ranges: from ``start`` in the chunk ``chunk_id`` to ``end`` (None: the end of the scope), both UTF-16 offsets from that chunk\'s start; ``end`` may run on into the following chunks while their orders are consecutive in the scope. ``position`` is where this segment starts (None: ``start``); a playback sends back each answer\'s ``next_position``. With ``collection_id`` only the collection\'s chunks are read.

## Properties

Name | Type
------------ | -------------
`kind` | string
`documentId` | string
`collectionId` | string
`chunkId` | string
`start` | number
`end` | number
`position` | [DocumentPosition](DocumentPosition.md)

## Example

```typescript
import type { DocumentSource } from ''

// TODO: Update the object below with actual values
const example = {
  "kind": null,
  "documentId": null,
  "collectionId": null,
  "chunkId": null,
  "start": null,
  "end": null,
  "position": null,
} satisfies DocumentSource

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as DocumentSource
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)




# Source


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
`text` | string
`offset` | number

## Example

```typescript
import type { Source } from ''

// TODO: Update the object below with actual values
const example = {
  "kind": null,
  "documentId": null,
  "collectionId": null,
  "chunkId": null,
  "start": null,
  "end": null,
  "position": null,
  "text": null,
  "offset": null,
} satisfies Source

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as Source
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)



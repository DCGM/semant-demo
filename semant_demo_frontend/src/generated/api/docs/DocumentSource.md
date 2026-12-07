
# DocumentSource

Read a document from ``start`` to ``end`` (None: to the end of the scope), skipping the chunks outside the collection when one is given.

## Properties

Name | Type
------------ | -------------
`kind` | string
`documentId` | string
`collectionId` | string
`start` | [DocumentPosition](DocumentPosition.md)
`end` | [DocumentPosition](DocumentPosition.md)

## Example

```typescript
import type { DocumentSource } from ''

// TODO: Update the object below with actual values
const example = {
  "kind": null,
  "documentId": null,
  "collectionId": null,
  "start": null,
  "end": null,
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



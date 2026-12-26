
# EntityDocument

A public document mentioning the entity, with the place of its first mention there.

## Properties

Name | Type
------------ | -------------
`documentId` | string
`title` | string
`library` | string
`yearIssued` | number
`mentionCount` | number
`chunkId` | string
`start` | number
`end` | number

## Example

```typescript
import type { EntityDocument } from ''

// TODO: Update the object below with actual values
const example = {
  "documentId": null,
  "title": null,
  "library": null,
  "yearIssued": null,
  "mentionCount": null,
  "chunkId": null,
  "start": null,
  "end": null,
} satisfies EntityDocument

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as EntityDocument
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)



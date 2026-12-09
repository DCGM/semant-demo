
# MentionItem


## Properties

Name | Type
------------ | -------------
`id` | string
`entity` | [EntityRef](EntityRef.md)
`entityType` | string
`documentId` | string
`chunkId` | string
`start` | number
`end` | number
`docStart` | number
`docEnd` | number
`text` | string
`leftContext` | string
`rightContext` | string
`yearIssued` | number
`linkState` | string
`confidence` | number
`origin` | string
`document` | [MentionDocument](MentionDocument.md)

## Example

```typescript
import type { MentionItem } from ''

// TODO: Update the object below with actual values
const example = {
  "id": null,
  "entity": null,
  "entityType": null,
  "documentId": null,
  "chunkId": null,
  "start": null,
  "end": null,
  "docStart": null,
  "docEnd": null,
  "text": null,
  "leftContext": null,
  "rightContext": null,
  "yearIssued": null,
  "linkState": null,
  "confidence": null,
  "origin": null,
  "document": null,
} satisfies MentionItem

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as MentionItem
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)



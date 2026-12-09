
# EntityListItem


## Properties

Name | Type
------------ | -------------
`id` | string
`type` | string
`name` | string
`aliases` | Array&lt;string&gt;
`wikidataId` | string
`nkcrId` | string
`peoplegatorId` | string
`mentionCount` | number
`documentCount` | number

## Example

```typescript
import type { EntityListItem } from ''

// TODO: Update the object below with actual values
const example = {
  "id": null,
  "type": null,
  "name": null,
  "aliases": null,
  "wikidataId": null,
  "nkcrId": null,
  "peoplegatorId": null,
  "mentionCount": null,
  "documentCount": null,
} satisfies EntityListItem

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as EntityListItem
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)



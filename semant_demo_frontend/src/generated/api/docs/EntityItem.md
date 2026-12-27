
# EntityItem

An identity: what its source says about it. Any field but ``id`` may be missing.

## Properties

Name | Type
------------ | -------------
`id` | string
`type` | string
`name` | string
`aliases` | Array&lt;string&gt;
`description` | string
`birthYear` | number
`deathYear` | number
`wikidataId` | string
`nkcrId` | string
`peoplegatorId` | string
`mentionCount` | number
`firstYear` | number
`lastYear` | number

## Example

```typescript
import type { EntityItem } from ''

// TODO: Update the object below with actual values
const example = {
  "id": null,
  "type": null,
  "name": null,
  "aliases": null,
  "description": null,
  "birthYear": null,
  "deathYear": null,
  "wikidataId": null,
  "nkcrId": null,
  "peoplegatorId": null,
  "mentionCount": null,
  "firstYear": null,
  "lastYear": null,
} satisfies EntityItem

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as EntityItem
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)



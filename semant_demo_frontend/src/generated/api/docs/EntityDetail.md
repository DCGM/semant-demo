
# EntityDetail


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
`attributes` | { [key: string]: number; }
`status` | string
`mergedIds` | Array&lt;string&gt;
`mentionCount` | number
`documentCount` | number
`firstYear` | number
`lastYear` | number
`nameVariants` | [Array&lt;NameVariant&gt;](NameVariant.md)
`topSources` | [Array&lt;EntitySource&gt;](EntitySource.md)
`complete` | boolean

## Example

```typescript
import type { EntityDetail } from ''

// TODO: Update the object below with actual values
const example = {
  "id": null,
  "type": null,
  "name": null,
  "aliases": null,
  "wikidataId": null,
  "nkcrId": null,
  "peoplegatorId": null,
  "attributes": null,
  "status": null,
  "mergedIds": null,
  "mentionCount": null,
  "documentCount": null,
  "firstYear": null,
  "lastYear": null,
  "nameVariants": null,
  "topSources": null,
  "complete": null,
} satisfies EntityDetail

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as EntityDetail
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)



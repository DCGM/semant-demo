
# EntityList


## Properties

Name | Type
------------ | -------------
`items` | [Array&lt;EntityListItem&gt;](EntityListItem.md)
`total` | number
`offset` | number
`limit` | number
`complete` | boolean

## Example

```typescript
import type { EntityList } from ''

// TODO: Update the object below with actual values
const example = {
  "items": null,
  "total": null,
  "offset": null,
  "limit": null,
  "complete": null,
} satisfies EntityList

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as EntityList
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)



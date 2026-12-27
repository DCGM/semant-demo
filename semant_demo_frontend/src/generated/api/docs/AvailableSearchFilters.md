
# AvailableSearchFilters

The configured filters, and which of the others this corpus database can answer.

## Properties

Name | Type
------------ | -------------
`filters` | [Array&lt;SearchFilter&gt;](SearchFilter.md)
`entities` | boolean

## Example

```typescript
import type { AvailableSearchFilters } from ''

// TODO: Update the object below with actual values
const example = {
  "filters": null,
  "entities": null,
} satisfies AvailableSearchFilters

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AvailableSearchFilters
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)



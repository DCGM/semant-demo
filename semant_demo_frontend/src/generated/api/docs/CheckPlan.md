
# CheckPlan

What a quality check would review (#980), before any model call or quota use.

## Properties

Name | Type
------------ | -------------
`requested` | number
`missing` | number
`unavailable` | number
`checkable` | number
`maxAnnotations` | number
`needsBound` | boolean
`toCheck` | number
`batchSize` | number
`batches` | number
`estimatedUsd` | number

## Example

```typescript
import type { CheckPlan } from ''

// TODO: Update the object below with actual values
const example = {
  "requested": null,
  "missing": null,
  "unavailable": null,
  "checkable": null,
  "maxAnnotations": null,
  "needsBound": null,
  "toCheck": null,
  "batchSize": null,
  "batches": null,
  "estimatedUsd": null,
} satisfies CheckPlan

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as CheckPlan
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)



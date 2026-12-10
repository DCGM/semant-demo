
# FixedMember

One annotation of a fixed selection and the versions it had when it was selected: its ``editVersion`` (#460) and ``attributeVersion`` (#331). Only these are kept, no field values.

## Properties

Name | Type
------------ | -------------
`id` | string
`editVersion` | number
`attributeVersion` | number

## Example

```typescript
import type { FixedMember } from ''

// TODO: Update the object below with actual values
const example = {
  "id": null,
  "editVersion": null,
  "attributeVersion": null,
} satisfies FixedMember

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as FixedMember
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)



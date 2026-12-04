
# FixedSelectionMembers

The annotations of a fixed selection, in the order they were saved, and what became of them. There is no per-annotation access state: every annotation of the collection is readable to whoever reads the collection, and losing that access denies the whole selection.

## Properties

Name | Type
------------ | -------------
`members` | [Array&lt;FixedMemberStatus&gt;](FixedMemberStatus.md)
`unchanged` | number
`changed` | number
`deleted` | number

## Example

```typescript
import type { FixedSelectionMembers } from ''

// TODO: Update the object below with actual values
const example = {
  "members": null,
  "unchanged": null,
  "changed": null,
  "deleted": null,
} satisfies FixedSelectionMembers

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as FixedSelectionMembers
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)



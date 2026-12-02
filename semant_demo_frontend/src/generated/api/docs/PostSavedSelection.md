
# PostSavedSelection

A live filter (``query``) or a fixed selection (``members``): exactly one of them.

## Properties

Name | Type
------------ | -------------
`name` | string
`query` | [LiveQuery](LiveQuery.md)
`members` | [Array&lt;FixedMember&gt;](FixedMember.md)

## Example

```typescript
import type { PostSavedSelection } from ''

// TODO: Update the object below with actual values
const example = {
  "name": null,
  "query": null,
  "members": null,
} satisfies PostSavedSelection

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as PostSavedSelection
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)



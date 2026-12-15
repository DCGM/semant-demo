
# AnnotationComparisonRequest

Two subsets of one collection\'s annotations to compare (#821), each a lexical annotation query: filters, or a fixed set (``annotation_ids``, e.g. a snapshot of the workspace selection, with every status in ``types``). ``facets``: the dimensions to compare them by, named as the facets of #667.

## Properties

Name | Type
------------ | -------------
`a` | [AnnotationFilters](AnnotationFilters.md)
`b` | [AnnotationFilters](AnnotationFilters.md)
`facets` | Array&lt;string&gt;

## Example

```typescript
import type { AnnotationComparisonRequest } from ''

// TODO: Update the object below with actual values
const example = {
  "a": null,
  "b": null,
  "facets": null,
} satisfies AnnotationComparisonRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AnnotationComparisonRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)



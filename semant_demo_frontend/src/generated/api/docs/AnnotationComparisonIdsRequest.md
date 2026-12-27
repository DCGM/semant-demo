
# AnnotationComparisonIdsRequest

The ids of the annotations of one ``part`` of a comparison (#821), of one ``value`` of ``facet`` when given (``value`` absent: the Missing line), exactly those the comparison counted there.

## Properties

Name | Type
------------ | -------------
`a` | [AnnotationFilters](AnnotationFilters.md)
`b` | [AnnotationFilters](AnnotationFilters.md)
`facets` | Array&lt;string&gt;
`part` | [ComparisonPart](ComparisonPart.md)
`facet` | string
`value` | string

## Example

```typescript
import type { AnnotationComparisonIdsRequest } from ''

// TODO: Update the object below with actual values
const example = {
  "a": null,
  "b": null,
  "facets": null,
  "part": null,
  "facet": null,
  "value": null,
} satisfies AnnotationComparisonIdsRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AnnotationComparisonIdsRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)



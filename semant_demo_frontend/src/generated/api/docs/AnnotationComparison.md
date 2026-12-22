
# AnnotationComparison

Two subsets compared (#821): how many annotations each holds and how many both, and each dimension asked for, counted in each subset and in the overlap. Subsets may overlap; nothing assumes they are disjoint. A dimension that cannot be counted (annotations in more than 10,000 documents) is left out.

## Properties

Name | Type
------------ | -------------
`total` | [PartCounts](PartCounts.md)
`facets` | [Array&lt;ComparisonFacet&gt;](ComparisonFacet.md)

## Example

```typescript
import type { AnnotationComparison } from ''

// TODO: Update the object below with actual values
const example = {
  "total": null,
  "facets": null,
} satisfies AnnotationComparison

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AnnotationComparison
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)




# AnnotationCrosstabRequest

A two-dimensional cross-tabulation of a lexical annotation query (#820): the annotations of the query counted by a value of ``rows`` and of ``columns`` at once (facet names as for ``AnnotationFacetsRequest``). With an attribute among them, the population is the confirmed annotations of the query whose tag the attribute applies to, as its accepted values count (#819).

## Properties

Name | Type
------------ | -------------
`tagIds` | Array&lt;string&gt;
`types` | [Array&lt;SpanType&gt;](SpanType.md)
`q` | string
`rankingQuery` | string
`textScope` | [TextScope](TextScope.md)
`documentIds` | Array&lt;string&gt;
`documentFilters` | [DocumentFilters](DocumentFilters.md)
`attributeValues` | Array&lt;string&gt;
`attributeUnassigned` | Array&lt;string&gt;
`near` | [NearFilter](NearFilter.md)
`annotationIds` | Array&lt;string&gt;
`rows` | string
`columns` | string

## Example

```typescript
import type { AnnotationCrosstabRequest } from ''

// TODO: Update the object below with actual values
const example = {
  "tagIds": null,
  "types": null,
  "q": null,
  "rankingQuery": null,
  "textScope": null,
  "documentIds": null,
  "documentFilters": null,
  "attributeValues": null,
  "attributeUnassigned": null,
  "near": null,
  "annotationIds": null,
  "rows": null,
  "columns": null,
} satisfies AnnotationCrosstabRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AnnotationCrosstabRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)



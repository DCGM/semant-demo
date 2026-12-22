
# AnnotationListRequest

One page of the annotation query as concordance rows, as a request body (#821): the GET list\'s parameters, for a query whose ``annotation_ids`` are too many for a URL (the workspace\'s *Only these annotations* filter).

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
`ranking` | [AnnotationRanking](AnnotationRanking.md)
`sort` | [AnnotationSort](AnnotationSort.md)
`descending` | boolean
`sortAttribute` | string
`limit` | number
`offset` | number

## Example

```typescript
import type { AnnotationListRequest } from ''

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
  "ranking": null,
  "sort": null,
  "descending": null,
  "sortAttribute": null,
  "limit": null,
  "offset": null,
} satisfies AnnotationListRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AnnotationListRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)



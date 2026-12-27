
# CheckAnnotationsRequest

Request body of ``POST /api/ai/check_annotations`` and its ``/plan`` (#980): a bounded LLM review of a fixed set of the collection\'s annotations. Nothing is changed and nothing is stored.

## Properties

Name | Type
------------ | -------------
`collectionId` | string
`scope` | [AnnotationChatScope](AnnotationChatScope.md)
`annotationIds` | Array&lt;string&gt;
`result` | [AnnotationResultSet](AnnotationResultSet.md)
`check` | [CheckKind](CheckKind.md)
`tagId` | string
`attributeIds` | Array&lt;string&gt;
`bound` | [CheckBound](CheckBound.md)
`limit` | number
`seed` | number

## Example

```typescript
import type { CheckAnnotationsRequest } from ''

// TODO: Update the object below with actual values
const example = {
  "collectionId": null,
  "scope": null,
  "annotationIds": null,
  "result": null,
  "check": null,
  "tagId": null,
  "attributeIds": null,
  "bound": null,
  "limit": null,
  "seed": null,
} satisfies CheckAnnotationsRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as CheckAnnotationsRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)



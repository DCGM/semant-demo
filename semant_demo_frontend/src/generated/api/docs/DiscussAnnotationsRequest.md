
# DiscussAnnotationsRequest

Request body for ``POST /api/ai/discuss_annotations`` (#978): a question about a fixed set of the collection\'s annotations. The client resolves the set when its conversation starts and sends the same ids (and ``seed``) with every turn, with the full chat history; the server reads the evidence again each turn.

## Properties

Name | Type
------------ | -------------
`collectionId` | string
`scope` | [AnnotationChatScope](AnnotationChatScope.md)
`annotationIds` | Array&lt;string&gt;
`result` | [AnnotationResultSet](AnnotationResultSet.md)
`seed` | number
`messages` | [Array&lt;SpanChatMessage&gt;](SpanChatMessage.md)

## Example

```typescript
import type { DiscussAnnotationsRequest } from ''

// TODO: Update the object below with actual values
const example = {
  "collectionId": null,
  "scope": null,
  "annotationIds": null,
  "result": null,
  "seed": null,
  "messages": null,
} satisfies DiscussAnnotationsRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as DiscussAnnotationsRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)



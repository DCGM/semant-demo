
# ExplainSelectionRequest

A part (``selected_text``) of the answer ``answer`` to explain, by the configuration that gave it. ``chunk_ids``: that answer\'s sources, its ``[docK]`` citing ``chunk_ids[K - 1]``; the server reads them again (#554). ``history``: the turns before that answer.

## Properties

Name | Type
------------ | -------------
`ragId` | string
`selectedText` | string
`answer` | string
`history` | [Array&lt;ChatTurn&gt;](ChatTurn.md)
`chunkIds` | Array&lt;string&gt;

## Example

```typescript
import type { ExplainSelectionRequest } from ''

// TODO: Update the object below with actual values
const example = {
  "ragId": null,
  "selectedText": null,
  "answer": null,
  "history": null,
  "chunkIds": null,
} satisfies ExplainSelectionRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ExplainSelectionRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)



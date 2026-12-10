
# DocumentChatRequest

A question about a document (#248), or its summary. ``focus``: what the user selected in the reader, which the question may be about (\"what does this mean?\"); omitted when nothing is selected, and never sent with ``summarize`` (a summary is of the document).

## Properties

Name | Type
------------ | -------------
`question` | string
`summarize` | [SummaryLength](SummaryLength.md)
`history` | [Array&lt;ChatTurn&gt;](ChatTurn.md)
`strategy` | string
`focus` | [DocumentChatRequestFocus](DocumentChatRequestFocus.md)

## Example

```typescript
import type { DocumentChatRequest } from ''

// TODO: Update the object below with actual values
const example = {
  "question": null,
  "summarize": null,
  "history": null,
  "strategy": null,
  "focus": null,
} satisfies DocumentChatRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as DocumentChatRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)



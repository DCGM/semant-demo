
# RagChatRequest

A question to the Chat assistant\'s configuration ``rag_id`` (#932), answered as NDJSON chat events. ``history``: the earlier turns, an answer\'s ``[docK]`` citing its ``chunk_ids[K - 1]``; the server reads the last answer\'s sources again by id (#554) and never takes source text from the client. ``vector``: the search vector of every retrieval (``GET /api/search/vectors``); None: the default.

## Properties

Name | Type
------------ | -------------
`ragId` | string
`question` | string
`history` | [Array&lt;ChatTurn&gt;](ChatTurn.md)
`vector` | string

## Example

```typescript
import type { RagChatRequest } from ''

// TODO: Update the object below with actual values
const example = {
  "ragId": null,
  "question": null,
  "history": null,
  "vector": null,
} satisfies RagChatRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as RagChatRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)




# SearchChatRequest

A question about search results (#245, #931), or their summary. ``chunk_ids`` are the results the chat is about, in result order: the search\'s whole ranking (its ``ranked_ids``) or the user\'s selection of them; a summary is of the first ``MAX_SEARCH_CHAT_RESULTS``. ``criteria``, ``user_collection_id`` and ``vector`` are those of the search. The server reads the passages again under them, so an id the search could not have returned is left out (ADR 0006); a question about many results searches only within them.

## Properties

Name | Type
------------ | -------------
`question` | string
`summarize` | [SummaryLength](SummaryLength.md)
`history` | [Array&lt;ChatTurn&gt;](ChatTurn.md)
`strategy` | string
`chunkIds` | Array&lt;string&gt;
`criteria` | [SearchCriteria](SearchCriteria.md)
`userCollectionId` | string
`vector` | string

## Example

```typescript
import type { SearchChatRequest } from ''

// TODO: Update the object below with actual values
const example = {
  "question": null,
  "summarize": null,
  "history": null,
  "strategy": null,
  "chunkIds": null,
  "criteria": null,
  "userCollectionId": null,
  "vector": null,
} satisfies SearchChatRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as SearchChatRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)




# CollectionChatRequest

A question about a user collection (#247): its passages and facts (statistics, tags, its documents\' metadata) are read for it. There is no summary of a whole collection, so ``summarize`` is refused. ``vector``: the search vector the question\'s queries are embedded with (``GET /api/search/vectors``); None: the default.

## Properties

Name | Type
------------ | -------------
`question` | string
`summarize` | [SummaryLength](SummaryLength.md)
`history` | [Array&lt;ChatTurn&gt;](ChatTurn.md)
`strategy` | string
`vector` | string

## Example

```typescript
import type { CollectionChatRequest } from ''

// TODO: Update the object below with actual values
const example = {
  "question": null,
  "summarize": null,
  "history": null,
  "strategy": null,
  "vector": null,
} satisfies CollectionChatRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as CollectionChatRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)



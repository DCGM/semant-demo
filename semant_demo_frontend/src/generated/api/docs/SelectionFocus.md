
# SelectionFocus

Text the user selected in the reader (#843): from ``start`` in chunk ``chunk_id`` to ``end``, half-open, in UTF-16 code units of that chunk\'s text; ``end`` may run on into the following chunks, as a span\'s does (ADR 0006, ``annotations/offsets.py``). The server reads the text.

## Properties

Name | Type
------------ | -------------
`kind` | string
`chunkId` | string
`start` | number
`end` | number

## Example

```typescript
import type { SelectionFocus } from ''

// TODO: Update the object below with actual values
const example = {
  "kind": null,
  "chunkId": null,
  "start": null,
  "end": null,
} satisfies SelectionFocus

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as SelectionFocus
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)



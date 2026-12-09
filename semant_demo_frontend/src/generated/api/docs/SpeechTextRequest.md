
# SpeechTextRequest

The next segment of a source, as text: what the browser\'s own speech reads. Nothing is synthesized or charged; a document is read under the caller\'s access, as for audio.

## Properties

Name | Type
------------ | -------------
`source` | [Source](Source.md)
`segmentIndex` | number

## Example

```typescript
import type { SpeechTextRequest } from ''

// TODO: Update the object below with actual values
const example = {
  "source": null,
  "segmentIndex": null,
} satisfies SpeechTextRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as SpeechTextRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)



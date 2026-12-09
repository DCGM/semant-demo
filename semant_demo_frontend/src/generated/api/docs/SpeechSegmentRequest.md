
# SpeechSegmentRequest


## Properties

Name | Type
------------ | -------------
`source` | [Source](Source.md)
`model` | string
`language` | string
`voice` | string
`sourceLanguage` | string
`playbackId` | string
`segmentIndex` | number
`playbackRate` | number

## Example

```typescript
import type { SpeechSegmentRequest } from ''

// TODO: Update the object below with actual values
const example = {
  "source": null,
  "model": null,
  "language": null,
  "voice": null,
  "sourceLanguage": null,
  "playbackId": null,
  "segmentIndex": null,
  "playbackRate": null,
} satisfies SpeechSegmentRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as SpeechSegmentRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)



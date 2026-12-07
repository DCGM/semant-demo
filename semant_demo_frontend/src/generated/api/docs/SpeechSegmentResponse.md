
# SpeechSegmentResponse


## Properties

Name | Type
------------ | -------------
`audio` | string
`mediaType` | string
`model` | string
`voice` | string
`language` | string
`documentRange` | [DocumentRange](DocumentRange.md)
`textRange` | [TextRange](TextRange.md)
`nextPosition` | [DocumentPosition](DocumentPosition.md)
`nextOffset` | number
`characters` | number

## Example

```typescript
import type { SpeechSegmentResponse } from ''

// TODO: Update the object below with actual values
const example = {
  "audio": null,
  "mediaType": null,
  "model": null,
  "voice": null,
  "language": null,
  "documentRange": null,
  "textRange": null,
  "nextPosition": null,
  "nextOffset": null,
  "characters": null,
} satisfies SpeechSegmentResponse

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as SpeechSegmentResponse
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)



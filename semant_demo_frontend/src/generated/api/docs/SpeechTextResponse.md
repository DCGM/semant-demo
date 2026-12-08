
# SpeechTextResponse


## Properties

Name | Type
------------ | -------------
`text` | string
`documentRange` | [DocumentRange](DocumentRange.md)
`textRange` | [TextRange](TextRange.md)
`nextPosition` | [DocumentPosition](DocumentPosition.md)
`nextOffset` | number

## Example

```typescript
import type { SpeechTextResponse } from ''

// TODO: Update the object below with actual values
const example = {
  "text": null,
  "documentRange": null,
  "textRange": null,
  "nextPosition": null,
  "nextOffset": null,
} satisfies SpeechTextResponse

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as SpeechTextResponse
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)



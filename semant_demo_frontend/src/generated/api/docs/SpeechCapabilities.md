
# SpeechCapabilities


## Properties

Name | Type
------------ | -------------
`defaultModel` | string
`models` | [Array&lt;SpeechModelInfo&gt;](SpeechModelInfo.md)
`maxTextChars` | number
`available` | boolean

## Example

```typescript
import type { SpeechCapabilities } from ''

// TODO: Update the object below with actual values
const example = {
  "defaultModel": null,
  "models": null,
  "maxTextChars": null,
  "available": null,
} satisfies SpeechCapabilities

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as SpeechCapabilities
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)



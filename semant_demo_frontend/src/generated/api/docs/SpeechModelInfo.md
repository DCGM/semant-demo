
# SpeechModelInfo


## Properties

Name | Type
------------ | -------------
`id` | string
`label` | string
`provider` | string
`languages` | [Array&lt;SpeechLanguage&gt;](SpeechLanguage.md)
`estimatedUsdPerCharacter` | number

## Example

```typescript
import type { SpeechModelInfo } from ''

// TODO: Update the object below with actual values
const example = {
  "id": null,
  "label": null,
  "provider": null,
  "languages": null,
  "estimatedUsdPerCharacter": null,
} satisfies SpeechModelInfo

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as SpeechModelInfo
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)



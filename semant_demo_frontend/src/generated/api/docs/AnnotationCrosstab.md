
# AnnotationCrosstab

Counts of a cross-tabulation (#820). ``cells[i][j]``: annotations of the population with row value ``i`` and column value ``j``; the last row and column are the Missing lines (no value of the axis). None: not counted (the Missing row of a tag or status axis with values not shown).

## Properties

Name | Type
------------ | -------------
`rows` | [CrosstabAxis](CrosstabAxis.md)
`columns` | [CrosstabAxis](CrosstabAxis.md)
`total` | number
`confirmedApplicable` | Array&lt;string&gt;
`cells` | Array&lt;Array&lt;number | null&gt;&gt;

## Example

```typescript
import type { AnnotationCrosstab } from ''

// TODO: Update the object below with actual values
const example = {
  "rows": null,
  "columns": null,
  "total": null,
  "confirmedApplicable": null,
  "cells": null,
} satisfies AnnotationCrosstab

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AnnotationCrosstab
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)



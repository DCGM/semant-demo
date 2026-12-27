import type { AnnotationSetFact } from './useSpanDiscussion'

/** The collapsed line of the counts under an answer about an annotation set (#979). */
export function factsSummary (facts: readonly AnnotationSetFact[]): string {
  const total = facts.find(f => !f.attribute)?.total
  return total == null
    ? 'Computed statistics'
    : `Computed statistics: over all ${total} ${total === 1 ? 'annotation' : 'annotations'} of the set`
}

/** What one fact counts: a dimension over the set, or an attribute over its confirmed annotations (#334). */
export function factHeading (fact: AnnotationSetFact): string {
  if (fact.attribute) {
    return `${fact.name} (${fact.total} confirmed ${fact.total === 1 ? 'annotation' : 'annotations'} it applies to` +
      `${fact.multi_valued ? '; several values each' : ''})`
  }
  return fact.distinct != null ? `${fact.name} (${fact.distinct} ${fact.distinct === 1 ? 'document' : 'documents'})` : fact.name
}

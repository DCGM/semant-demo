import { plural } from 'src/shared/plural'
import type { ChatCoverage } from './useScopedChat'

const POSITION: Record<string, string> = { beginning: 'beginning', middle: 'middle', end: 'end' }

/**
 * The note under a document chat answer that was not based on every passage of the document in
 * the collection: a part of them (`part`: its first ones that fit, or those that could be read),
 * or the passages chosen for the question
 * (`retrieved`, #843) by a search or at a position of the document, with the user's selection or
 * annotation and its surroundings (`focus`), or only those (also when the selection itself then
 * did not fit: `focus` null, no `retrieval`).
 */
export function documentCoverageText (coverage: ChatCoverage): string {
  const { usedChunks: used, totalChunks: total, retrieval, focus } = coverage
  if (coverage.coverage === 'part') return `Based on ${used} of the ${total} passages in the collection.`
  const passages = used === 1 ? 'passage' : 'passages'
  if (used === 0) return `No passage of the ${total} in the collection was found for this question.`
  if (focus) {
    const selected = focus === 'annotation' ? 'the annotation' : 'the selection'
    const how = !retrieval
      ? 'the passages around it'
      : retrieval in POSITION ? `passages from the ${POSITION[retrieval]} of the document` : 'passages found for this question'
    return `Based on ${selected} and ${how}: ${used} ${passages} of the ${total} in the collection.`
  }
  // Chosen around a selection that then did not fit the model's input (no search, no range).
  if (!retrieval) return `Based on ${used} ${passages} around the selection, of the ${total} in the collection.`
  if (retrieval in POSITION) {
    return `Based on ${used} ${passages} from the ${POSITION[retrieval]} of the document (of ${total} in the collection).`
  }
  return `Based on ${used} ${passages} found for this question, of the ${total} in the collection.`
}

/**
 * The note under a Search chat answer that was not based on every result asked about: the first
 * ones (`part`: those that fit, or a summary's first results), or the results chosen for the
 * question (`retrieved`, #931) by a search within them or as the best-ranked ones (`top`).
 */
export function searchCoverageText (coverage: ChatCoverage): string {
  const { usedChunks: used, totalChunks: total, retrieval } = coverage
  if (coverage.coverage === 'part') return `Based on the first ${used} of ${total} results.`
  if (used === 0) return `None of the ${total} results was found for this question.`
  if (retrieval === 'top') return `Based on the ${used} best-ranked of ${total} results.`
  return `Based on ${plural(used, 'result')} found for this question, of ${total}.`
}

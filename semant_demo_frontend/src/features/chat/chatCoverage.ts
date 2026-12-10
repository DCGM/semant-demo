import { plural } from 'src/shared/plural'
import type { ChatCoverage, ChatFact } from './useScopedChat'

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

const FACT_NAMES: Record<ChatFact, string> = { stats: 'statistics', tags: 'tags', documents: 'documents list' }

/** "statistics, tags and documents list", in the server's order. */
function factList (facts: readonly ChatFact[]): string {
  const names = facts.map(fact => FACT_NAMES[fact])
  return names.length > 1 ? `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}` : names[0] ?? ''
}

/**
 * The note under a collection chat answer (#247), always given: the passages a search within the
 * collection found for the question (`retrieval` search) and the collection facts it read
 * (`facts`); without a search, only the facts, or only the collection's name and description.
 */
export function collectionCoverageText (coverage: ChatCoverage): string {
  const { usedChunks: used, totalChunks: total, retrieval } = coverage
  const facts = coverage.facts ?? []
  const read = facts.length ? `the collection's ${factList(facts)}` : ''
  if (!retrieval) return read ? `Based on ${read}.` : "Based on the collection's name and description only."
  const also = read ? ` Also read ${read}.` : ''
  if (total === 0) return `The collection has no passages to search.${also}`
  if (used === 0) return `No passage of the ${total} in the collection was found for this question.${also}`
  return `Based on ${plural(used, 'passage')} found for this question, of the ${total} in the collection.${also}`
}

/**
 * The note under an answer of a Chat Assistant configuration the user chose (#986), `name`: it
 * searched the chat's scope itself, e.g. "Answered by Agentic-RAG from 5 passages it found, of the
 * 120 here."
 */
export function strategyCoverageText (coverage: ChatCoverage, name: string): string {
  const { usedChunks: used, totalChunks: total } = coverage
  const found = used === 0 ? 'no passage it found' : `${used} ${used === 1 ? 'passage' : 'passages'} it found`
  return `Answered by ${name} from ${found}, of the ${total} here.`
}

/** Added to the note when a strategy was chosen but Standard answered (a question about a selection or annotation). */
export const STANDARD_INSTEAD_TEXT = 'Questions about a selection or annotation are answered with Standard.'

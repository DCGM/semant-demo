/**
 * The document chat's wording, shared by the collection reader (#248) and the public document
 * view (#1022). Summaries are the chat's answers (#245, #651): the server summarizes the chat's
 * scope, and a long document's summary of its first passages says so as partial coverage.
 */

/** Questions suggested while the conversation is empty: about the whole document. */
export const DOCUMENT_CHAT_QUESTIONS: readonly string[] = [
  'Who are the people and places mentioned, and what is their role?',
  'When and where does this take place?'
]

export const DOCUMENT_CHAT_EMPTY_TEXT =
  'Summarize this document or ask a question about it. Answers cite its passages as S1, S2…; click one to show it in the text.'

/** What the next question is about: the document's passages in a collection, or all of a public document. */
export function documentChatScopeLabel (collectionId: string | null): string {
  return collectionId === null ? 'Asking about this document' : "Asking about this document's passages in the collection"
}

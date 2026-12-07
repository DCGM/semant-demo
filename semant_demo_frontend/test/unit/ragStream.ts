/**
 * The Chat assistant's answer as `POST /api/rag/chat` streams it (#932): the text, its sources
 * (each with the passage, `[docN]` citing the N-th) and the end, as NDJSON.
 */
export function ragAnswer (text: string, sources: Record<string, unknown>[]): Response {
  const events = [
    { event: 'delta', text },
    {
      event: 'sources',
      sources: sources.map((passage, i) => ({ citation: i + 1, chunk_id: passage.id, document_id: passage.document, passage }))
    },
    { event: 'end', coverage: 'retrieved', used_chunks: sources.length, total_chunks: sources.length, strategy: 'r1' }
  ]
  return new Response(events.map((event) => JSON.stringify(event) + '\n').join(''),
    { status: 200, headers: { 'Content-Type': 'application/x-ndjson' } })
}

/** The configuration list of `GET /api/rag/configurations`: one that reads the history and explains. */
export const RAG_CONFIGURATIONS = [{ id: 'r1', name: 'RAG', description: '', history: true, explain: true }]

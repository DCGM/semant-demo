import type { RouteLocationRaw } from 'vue-router'

/**
 * Contextual Help links of the application's pages (#875): each names an article and, if
 * useful, one of its sections by heading id. test/unit/helpManual.spec.ts checks that every
 * entry resolves in the bundled manual, so renaming an article or heading cannot silently
 * break a page's link. Add an entry when a page links to a new article (#876).
 */
export type HelpTopic = 'documentSearch' | 'collections' | 'annotations'

export const HELP_TOPICS: Record<HelpTopic, { article: string, section: string | null }> = {
  documentSearch: { article: 'search', section: null },
  collections: { article: 'collections', section: null },
  annotations: { article: 'annotations', section: null }
}

/** The Help route of an article and optional section. */
export function helpRoute (articleId?: string, section?: string | null): RouteLocationRaw {
  return {
    name: 'help',
    params: articleId ? { articleId } : {},
    ...(section ? { hash: `#${section}` } : {})
  }
}

/** The Help route of a page's contextual topic. */
export const helpTopicRoute = (topic: HelpTopic): RouteLocationRaw =>
  helpRoute(HELP_TOPICS[topic].article, HELP_TOPICS[topic].section)

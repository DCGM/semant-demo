import type { EntityItem } from 'src/generated/api'

// How an identity is presented wherever it is shown (#948): its card, and later the identity
// selector (#996) and the reader (#997).

export interface AuthorityLink {
  label: string
  id: string
  href: string
}

/**
 * The records of the identity in public authority files: Wikidata and the Czech national
 * authority file (NKČR). The PeopleGator id is not one: every imported identity has it.
 */
export function authorityLinks (entity: Pick<EntityItem, 'wikidataId' | 'nkcrId'>): AuthorityLink[] {
  const links: AuthorityLink[] = []
  if (entity.wikidataId) {
    links.push({ label: 'Wikidata', id: entity.wikidataId, href: `https://www.wikidata.org/wiki/${encodeURIComponent(entity.wikidataId)}` })
  }
  if (entity.nkcrId) {
    links.push({
      label: 'NKČR',
      id: entity.nkcrId,
      href: `https://aleph.nkp.cz/F/?func=find-c&local_base=aut&ccl_term=ica=${encodeURIComponent(entity.nkcrId)}`
    })
  }
  return links
}

/** "1801–1875", "born 1832", "died 1856"; empty when neither year is known. */
export function lifeYears (entity: Pick<EntityItem, 'birthYear' | 'deathYear'>): string {
  const { birthYear, deathYear } = entity
  if (birthYear != null && deathYear != null) return `${birthYear}–${deathYear}`
  if (birthYear != null) return `born ${birthYear}`
  return deathYear != null ? `died ${deathYear}` : ''
}

/** "Jan Novák (1801–1875)": the name on one line, with what is known of the life years. */
export function nameWithYears (entity: Pick<EntityItem, 'name' | 'birthYear' | 'deathYear'>): string {
  const years = lifeYears(entity)
  return years ? `${entityName(entity)} (${years})` : entityName(entity)
}

/** The type as shown; `person` is the only one imported now. */
export function typeLabel (type: string | null | undefined): string {
  return type ? type.charAt(0).toUpperCase() + type.slice(1) : ''
}

export const entityName = (entity: Pick<EntityItem, 'name'>) => entity.name || 'Unnamed identity'

/** A text on one line: line breaks of the page and other runs of white space become a space. */
export const oneLine = (text: string) => text.replace(/\s+/g, ' ')

const numbers = new Intl.NumberFormat('en')
/** "1 mention", "1,204 mentions". */
export const counted = (n: number, noun: string, plural = `${noun}s`) => `${numbers.format(n)} ${n === 1 ? noun : plural}`

/** The years of the documents with an identity's mentions: "published 1851–1860"; empty without any. */
export function mentionYears ({ firstYear, lastYear }: Pick<EntityItem, 'firstYear' | 'lastYear'>): string {
  if (firstYear == null || lastYear == null) return ''
  return firstYear === lastYear ? `published in ${firstYear}` : `published ${firstYear}–${lastYear}`
}

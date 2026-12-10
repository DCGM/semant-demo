import type { Token } from 'marked'

export const NAME: RegExp
export const IMAGE_SCHEME: string
export const FRONT_MATTER: RegExp
export function namedImageId (href: string): string | null
export function lexArticle (body: string): Token[]
export function imagesOf (tokens: Token[]): { href: string, alt: string }[]
export function shownImageIds (articleFile: string): string[]

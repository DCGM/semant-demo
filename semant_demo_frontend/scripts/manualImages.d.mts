// Types of scripts/manualImages.mjs for the unit tests (test/unit/manualImages.spec.ts).
export const DOCS_DIR: string
export const BUNDLE_DIR: string
export const MANIFEST: string
export function imageIdsOf (markdown: string): string[]
export function referencedImages (docsDir?: string): Map<string, string[]>
export function cleanBundle (dir: string): void
export function writeManifest (dir: string, commit: string, ids?: string[]): void
export function verifyBundle (dir: string, options?: { commit?: string, ids?: string[] }): string[]

import { ref, type InjectionKey } from 'vue'
import { AnnotationExportScope, type AnnotationExportRequest } from 'src/generated/api'
import { defaultExportOptions, downloadExport, exportFailure, type ExportOptions, type ExportResult } from './annotationExport'

/**
 * The export of the annotation workspace (#719, #826): its options and the file being written, held
 * by the page. The Export sidebar panel only shows them: the page is kept alive (#545) and its sidebar
 * panels are removed while it is hidden, so a file being written survives leaving the page and coming
 * back, and the rail's busy state always follows it. The page aborts it when it is unmounted, and
 * provides it to the panel (`ANNOTATION_EXPORT`).
 */
export function useAnnotationExport () {
  const options = ref<ExportOptions>(defaultExportOptions(AnnotationExportScope.collection))
  const running = ref(false)
  const error = ref<string | null>(null)
  const result = ref<ExportResult | null>(null)
  /** The panel chose its first scope (then it keeps the user's while it can be exported). */
  const started = ref(false)
  let controller: AbortController | null = null

  async function start (collectionId: string, request: AnnotationExportRequest) {
    if (running.value) return
    running.value = true
    error.value = null
    result.value = null
    const own = new AbortController()
    controller = own
    try {
      result.value = await downloadExport(collectionId, request, own.signal)
    } catch (e) {
      if (!own.signal.aborted) error.value = await exportFailure(e)
    } finally {
      if (controller === own) {
        running.value = false
        controller = null
      }
    }
  }

  /** Ends a file being written; nothing is saved. */
  function abort () {
    controller?.abort()
    controller = null
    running.value = false
  }

  /** Another collection: nothing of this one's export applies. */
  function reset () {
    abort()
    options.value = defaultExportOptions(AnnotationExportScope.collection)
    error.value = null
    result.value = null
    started.value = false
  }

  return { options, running, error, result, started, start, abort, reset }
}

export type AnnotationExportRun = ReturnType<typeof useAnnotationExport>

/** How the page gives its export to the Export panel. */
export const ANNOTATION_EXPORT: InjectionKey<AnnotationExportRun> = Symbol('annotation-export')

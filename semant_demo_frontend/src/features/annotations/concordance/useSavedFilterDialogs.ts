import { useQuasar } from 'quasar'
import { SavedSelectionKind, type SavedSelection } from 'src/generated/api'
import { plural } from 'src/shared/plural'
import { useAnnotationSelectionStore } from '../annotationSelectionStore'
import { useSavedFiltersStore } from './savedFiltersStore'

/** The name prompts, confirmations and notifications of saved filter and fixed selection writes
 * (#824, #825), shared by the saved filters menu and the open saved selection's header. */
export function useSavedFilterDialogs () {
  const $q = useQuasar()
  const saved = useSavedFiltersStore()
  const selection = useAnnotationSelectionStore()

  async function run (write: () => Promise<void>, done: string) {
    try {
      await write()
      $q.notify({ type: 'positive', message: done })
    } catch (e) {
      $q.notify({ type: 'negative', message: e instanceof Error ? e.message : String(e) })
    }
  }

  function askName (title: string, value: string, ok: string, then: (name: string) => Promise<void>) {
    $q.dialog({
      title,
      prompt: { model: value, type: 'text', isValid: (v: string) => !!v.trim() && v.trim().length <= 200, counter: true, maxlength: 200 },
      ok: { label: ok, color: 'primary', unelevated: true },
      cancel: { flat: true, color: 'primary' }
    }).onOk((name: string) => { void then(name.trim()) })
  }

  return {
    run,
    /** Asks a name and saves the current filters; `saved` gets the new filter's id once it is saved. */
    saveAs (savedAs?: (id: string) => void) {
      if (!saved.savable) return
      const active = saved.active
      askName(active ? 'Save as a new saved filter' : 'Save current filters', active ? `${active.name} (copy)` : '', 'Save',
        name => run(async () => {
          await saved.saveAs(name)
          if (saved.activeId) savedAs?.(saved.activeId)
        }, `Saved “${name}”.`))
    },
    saveSelection () {
      const count = selection.size
      askName(`Save ${plural(count, 'selected annotation')} as a fixed selection`, '', 'Save',
        name => run(() => saved.saveSelection(name), `Saved the fixed selection “${name}” of ${plural(count, 'annotation')}.`))
    },
    rename (item: SavedSelection) {
      askName(item.kind === SavedSelectionKind.fixed ? 'Rename fixed selection' : 'Rename saved filter', item.name, 'Rename', name => run(() => saved.rename(item.id, name), `Renamed to “${name}”.`))
    },
    remove (item: SavedSelection) {
      $q.dialog({
        title: item.kind === SavedSelectionKind.fixed ? 'Delete fixed selection' : 'Delete saved filter',
        message: `Delete “${item.name}” for everyone in this collection? No annotations change.`,
        ok: { label: 'Delete', color: 'negative', unelevated: true },
        cancel: { flat: true, color: 'primary' }
      }).onOk(() => { void run(() => saved.remove(item.id), `Deleted “${item.name}”.`) })
    }
  }
}

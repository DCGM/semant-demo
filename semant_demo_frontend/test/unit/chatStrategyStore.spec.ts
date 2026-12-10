import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

import { STANDARD, STANDARD_NAME, useChatStrategyStore } from 'src/features/chat/chatStrategyStore'
import { muteConsole } from './console'

// The app-wide AI chat strategy (#986): Standard unless the user picked a Chat Assistant
// configuration, remembered per browser.

const getConfigs = vi.fn()

vi.mock('src/shared/api', async () => ({
  ...(await vi.importActual<typeof import('src/shared/api')>('src/shared/api')),
  useApi: () => ({ default: { getAvalaibleRagConfigurationsApiRagConfigurationsGet: getConfigs } })
}))

const AGENT = { id: 'agent', name: 'Agentic-RAG', description: 'Tools.', history: false, explain: false, webSearch: false }
const ADAPTIVE = { id: 'adaptive', name: 'Adaptive-RAG', description: 'Retries.', history: true, explain: true, webSearch: true }

/** The store of a fresh page load. */
function pageLoad () {
  setActivePinia(createPinia())
  return useChatStrategyStore()
}

describe('useChatStrategyStore', () => {
  beforeEach(() => {
    localStorage.clear()
    getConfigs.mockReset()
    getConfigs.mockResolvedValue([AGENT, ADAPTIVE])
  })

  it('is Standard by default, which sends no strategy', async () => {
    const strategy = pageLoad()
    await strategy.load()

    expect([strategy.selected, strategy.requestStrategy(), strategy.nameOf(strategy.selected)])
      .toEqual([STANDARD, undefined, STANDARD_NAME])
  })

  it('remembers a picked configuration across page loads and sends it', async () => {
    const first = pageLoad()
    await first.load()
    first.selected = 'adaptive'

    const second = pageLoad()
    await second.load()

    expect([second.selected, second.requestStrategy(), second.selectedConfig?.webSearch]).toEqual(['adaptive', 'adaptive', true])
    expect(second.nameOf('agent')).toBe('Agentic-RAG')
  })

  it('sends the remembered configuration before the list is read, and falls back to Standard when it is gone', async () => {
    localStorage.setItem('semant.chat.strategy', 'retired')
    const strategy = pageLoad()
    expect(strategy.requestStrategy()).toBe('retired')

    await strategy.load()

    expect([strategy.selected, strategy.requestStrategy()]).toEqual([STANDARD, undefined])
  })

  it('choosing Standard forgets the stored choice', async () => {
    const strategy = pageLoad()
    strategy.selected = 'agent'
    strategy.selected = STANDARD

    expect(localStorage.getItem('semant.chat.strategy')).toBeNull()
  })

  it('a list that cannot be read leaves Standard in use', async () => {
    muteConsole('warn')
    getConfigs.mockRejectedValue(new Error('down'))
    const strategy = pageLoad()

    await strategy.load()

    expect([strategy.failed, strategy.selected]).toEqual([true, STANDARD])
  })
})

import { createStore, type StoreApi } from 'zustand/vanilla'
import { useStore } from 'zustand'
import type { Draft } from 'immer'
import type { Point } from '../geometry/matrix'
import { clampZoom, fitView, rotateViewBy, zoomAt, type Size, type ViewState } from '../geometry/view'
import type { PdfDocumentHandle } from '../pdf/types'
import { createProject, newId, pageKey } from '../model/factory'
import type { Id, PageKey, Project } from '../model/types'
import { emptyHistory, execute, redo, undo, type History } from './history'
import { sha256Hex } from '../io/hash'

export type ToolId = 'select' | 'pan' | 'place' | 'line' | 'connection' | 'route' | 'text' | 'measure' | 'area' | 'calibrate' | 'room'

export interface LoadedSource {
  bytes: Uint8Array
  pdf: PdfDocumentHandle
}

export type PdfOpener = (bytes: Uint8Array) => Promise<PdfDocumentHandle>

export interface EditorState {
  project: Project
  history: History
  dirty: boolean
  sources: Record<Id, LoadedSource>
  currentPage: PageKey | null
  views: Record<PageKey, ViewState>
  viewport: Size
  selection: Id[]
  tool: ToolId
  activeSymbolId: string | null
  /** obwód, do którego trafiają nowe punkty i trasy (null = bez obwodu) */
  activeCircuitId: Id | null
  status: string | null
  /** migawki zapisanych wersji */
  versionData: Record<Id, Project>

  exec(label: string, recipe: (draft: Draft<Project>) => void, mergeKey?: string): boolean
  undo(): void
  redo(): void
  setViewport(size: Size): void
  setView(view: ViewState): void
  fit(mode?: 'page' | 'width'): void
  zoomBy(factor: number, anchor?: Point): void
  setZoom(zoom: number): void
  rotateView(delta: 90 | -90): void
  goToPage(key: PageKey): void
  goToPageOffset(delta: number): void
  importPdf(fileName: string, bytes: Uint8Array): Promise<Id>
  setTool(tool: ToolId): void
  setActiveSymbol(id: string | null): void
  setActiveCircuit(id: Id | null): void
  select(ids: Id[], mode?: 'replace' | 'add' | 'toggle'): void
  setStatus(text: string | null): void
  replaceProject(project: Project, sources: Record<Id, LoadedSource>, versionData?: Record<Id, Project>): void
  saveVersion(name: string, note?: string): Id
  restoreVersion(id: Id): void
  deleteVersion(id: Id): void
}

export const DEFAULT_VIEW: ViewState = { zoom: 1, rotation: 0, panX: 0, panY: 0 }

export function currentView(s: Pick<EditorState, 'currentPage' | 'views'>): ViewState {
  return (s.currentPage && s.views[s.currentPage]) || DEFAULT_VIEW
}

export function currentPageData(s: Pick<EditorState, 'currentPage' | 'project'>) {
  return s.currentPage ? s.project.pages[s.currentPage] : undefined
}

export function createEditorStore(openPdf: PdfOpener): StoreApi<EditorState> {
  return createStore<EditorState>()((set, get) => {
    const updateView = (fn: (v: ViewState, page: Size) => ViewState) => {
      const s = get()
      const page = currentPageData(s)
      if (!page || !s.currentPage) return
      set({ views: { ...s.views, [s.currentPage]: fn(currentView(s), page) } })
    }

    return {
      project: createProject(),
      history: emptyHistory(),
      dirty: false,
      sources: {},
      currentPage: null,
      views: {},
      viewport: { width: 1000, height: 700 },
      selection: [],
      tool: 'select',
      activeSymbolId: null,
      activeCircuitId: null,
      status: null,
      versionData: {},

      exec(label, recipe, mergeKey) {
        const s = get()
        const r = execute(s.project, s.history, label, (d) => {
          recipe(d)
        }, mergeKey)
        if (!r.changed) return false
        const project = { ...r.state, updatedAt: new Date().toISOString() }
        set({ project, history: r.history, dirty: true, selection: s.selection.filter((id) => id in project.elements) })
        return true
      },

      undo() {
        const s = get()
        // import pliku jest początkiem projektu – jego cofnięcie zostawiłoby projekt bez stron
        if (s.history.past[s.history.past.length - 1]?.label.startsWith('Import ')) {
          set({ status: 'Import pliku nie podlega cofaniu – to początek projektu.' })
          return
        }
        const r = undo(s.project, s.history)
        if (!r.entry) return
        set({ project: r.state, history: r.history, dirty: true, selection: s.selection.filter((id) => id in r.state.elements), status: `Cofnięto: ${r.entry.label}` })
      },

      redo() {
        const s = get()
        const r = redo(s.project, s.history)
        if (!r.entry) return
        set({ project: r.state, history: r.history, dirty: true, selection: s.selection.filter((id) => id in r.state.elements), status: `Ponowiono: ${r.entry.label}` })
      },

      setViewport(size) {
        const s = get()
        if (s.viewport.width === size.width && s.viewport.height === size.height) return
        set({ viewport: size })
      },

      setView(view) {
        updateView(() => ({ ...view, zoom: clampZoom(view.zoom) }))
      },

      fit(mode = 'page') {
        const vp = get().viewport
        updateView((v, page) => fitView(page, vp, v.rotation, mode))
      },

      zoomBy(factor, anchor) {
        const vp = get().viewport
        updateView((v, page) => zoomAt(v, page, v.zoom * factor, anchor ?? { x: vp.width / 2, y: vp.height / 2 }))
      },

      setZoom(zoom) {
        const vp = get().viewport
        updateView((v, page) => zoomAt(v, page, zoom, { x: vp.width / 2, y: vp.height / 2 }))
      },

      rotateView(delta) {
        const vp = get().viewport
        updateView((v, page) => rotateViewBy(v, page, vp, delta))
      },

      goToPage(key) {
        const s = get()
        const page = s.project.pages[key]
        if (!page) return
        const views = s.views[key] ? s.views : { ...s.views, [key]: fitView(page, s.viewport, 0) }
        set({ currentPage: key, views, selection: [] })
      },

      goToPageOffset(delta) {
        const s = get()
        const i = s.currentPage ? s.project.pageOrder.indexOf(s.currentPage) : -1
        const next = s.project.pageOrder[i + delta]
        if (next) get().goToPage(next)
      },

      async importPdf(fileName, bytes) {
        const original = bytes.slice()
        const pdf = await openPdf(original)
        const sha256 = await sha256Hex(original)
        const existing = get().project.sources.find((src) => src.sha256 === sha256)
        if (existing) {
          await pdf.destroy()
          get().goToPage(pageKey(existing.id, 0))
          set({ status: `Plik ${fileName} jest już w projekcie.` })
          return existing.id
        }
        const id = newId('src')
        set((s) => ({ sources: { ...s.sources, [id]: { bytes: original, pdf } } }))
        get().exec(`Import ${fileName}`, (d) => {
          if (d.sources.length === 0 && d.name === 'Nowy projekt') d.name = fileName.replace(/\.(pdf|jpe?g|png|webp)$/i, '')
          d.sources.push({ id, fileName, sha256, byteLength: original.byteLength, pageCount: pdf.pageCount })
          for (const p of pdf.pages) {
            const key = pageKey(id, p.index)
            d.pages[key] = { key, sourceId: id, index: p.index, width: p.width, height: p.height, rotate: p.rotate, box: p.box }
            d.pageOrder.push(key)
          }
        })
        get().goToPage(pageKey(id, 0))
        set({ status: `Zaimportowano ${fileName} (${pdf.pageCount} str.)` })
        return id
      },

      setTool(tool) {
        set({ tool })
      },

      setActiveSymbol(id) {
        set({ activeSymbolId: id, tool: id ? 'place' : 'select' })
      },

      setActiveCircuit(id) {
        set({ activeCircuitId: id })
      },

      select(ids, mode = 'replace') {
        const cur = get().selection
        if (mode === 'replace') set({ selection: [...new Set(ids)] })
        else if (mode === 'add') set({ selection: [...new Set([...cur, ...ids])] })
        else {
          const s = new Set(cur)
          for (const id of ids) {
            if (s.has(id)) s.delete(id)
            else s.add(id)
          }
          set({ selection: [...s] })
        }
      },

      setStatus(text) {
        set({ status: text })
      },

      ...versionActions(get, set),

      replaceProject(project, sources, versionData = {}) {
        const old = get().sources
        for (const [id, src] of Object.entries(old)) if (!(id in sources)) void src.pdf.destroy()
        set({ project, sources, versionData, history: emptyHistory(), dirty: false, selection: [], views: {}, currentPage: null, activeCircuitId: null })
        const first = project.pageOrder[0]
        if (first) get().goToPage(first)
      },
    }
  })
}


/** Wersje: pełne migawki projektu zapisywane w pliku .planer (bez zagnieżdżonych wersji). */
function snapshot(p: Project): Project {
  return { ...p, versions: [] }
}

export function versionActions(get: () => EditorState, set: (p: Partial<EditorState>) => void) {
  return {
    saveVersion(name: string, note?: string) {
      const s = get()
      const id = newId('v')
      const snap = snapshot(s.project)
      s.exec(`Zapisz wersję „${name}”`, (d) => {
        d.versions.push({ id, name, createdAt: new Date().toISOString(), ...(note ? { note } : {}) })
      })
      set({ versionData: { ...get().versionData, [id]: snap } })
      return id
    },
    restoreVersion(id: Id) {
      const s = get()
      const snap = s.versionData[id]
      const meta = s.project.versions.find((v) => v.id === id)
      if (!snap || !meta) return
      // przywrócenie jest zwykłą operacją (można ją cofnąć); lista wersji zostaje zachowana
      s.exec(`Przywróć wersję „${meta.name}”`, (d) => {
        const versions = d.versions
        Object.assign(d, structuredClone({ ...snap, versions: [] }))
        d.versions = versions
      })
      const page = get().currentPage
      if (!page || !get().project.pages[page]) {
        const first = get().project.pageOrder[0]
        if (first) get().goToPage(first)
      }
    },
    deleteVersion(id: Id) {
      const s = get()
      s.exec('Usuń wersję', (d) => {
        d.versions = d.versions.filter((v) => v.id !== id)
      })
      const { [id]: _removed, ...rest } = get().versionData
      void _removed
      set({ versionData: rest })
    },
  }
}

let defaultStore: StoreApi<EditorState> | null = null
export function setEditorStore(store: StoreApi<EditorState>) {
  defaultStore = store
}
export function getEditorStore(): StoreApi<EditorState> {
  if (!defaultStore) throw new Error('Store nie został zainicjalizowany')
  return defaultStore
}
export function useEditor<T>(selector: (s: EditorState) => T): T {
  return useStore(getEditorStore(), selector)
}

/** Aktywny obwód, o ile nadal istnieje w projekcie (po cofnięciu/usunięciu obwodu – brak). */
export function activeCircuit(s: Pick<EditorState, 'activeCircuitId' | 'project'>) {
  return s.activeCircuitId ? s.project.circuits.find((c) => c.id === s.activeCircuitId) : undefined
}

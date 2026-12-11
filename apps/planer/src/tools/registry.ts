import type { Point } from '../geometry/matrix'
import type { Size, ViewState } from '../geometry/view'
import type { ToolId } from '../store/editor'

export interface ToolEvent {
  /** px względem obszaru roboczego */
  screen: Point
  /** pt w przestrzeni strony */
  page: Point
  view: ViewState
  pageSize: Size
  shift: boolean
  ctrl: boolean
  alt: boolean
  button: number
  target: Element
  pointerId: number
}

export interface Tool {
  down?(e: ToolEvent): void
  move?(e: ToolEvent): void
  up?(e: ToolEvent): void
  dblclick?(e: ToolEvent): void
  cancel?(): void
  /** Enter/Escape itp.; zwraca true jeśli obsłużono */
  key?(e: KeyboardEvent): boolean
}

const tools = new Map<ToolId, Tool>()

export function registerTool(id: ToolId, tool: Tool) {
  tools.set(id, tool)
}

export function getTool(id: ToolId): Tool {
  return tools.get(id) ?? {}
}

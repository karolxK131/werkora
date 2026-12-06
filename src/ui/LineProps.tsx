import type { LineElement } from '../model/types'

/** Właściwości linii – rozbudowywane w etapie 6. */
export function LinePropsSection({ el }: { el: LineElement }) {
  return (
    <div className="props" data-testid="props-line">
      <div className="prop-head">Linia ({el.kind})</div>
    </div>
  )
}

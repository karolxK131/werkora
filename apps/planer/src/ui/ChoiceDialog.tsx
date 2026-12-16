import { create } from 'zustand'

interface Choice {
  title: string
  text: string
  options: { id: string; label: string; primary?: boolean }[]
  /** podpis przycisku zamykającego (domyślnie „Anuluj”) */
  cancelLabel?: string
}

const useChoice = create<{ choice: (Choice & { resolve: (id: string | null) => void }) | null }>(() => ({ choice: null }))

/** Okno wyboru (bez blokujących okien przeglądarki). Zwraca id opcji lub null przy anulowaniu. */
export function askChoice(c: Choice): Promise<string | null> {
  return new Promise((resolve) => useChoice.setState({ choice: { ...c, resolve } }))
}

export function ChoiceDialog() {
  const c = useChoice((s) => s.choice)
  if (!c) return null
  const done = (id: string | null) => {
    useChoice.setState({ choice: null })
    c.resolve(id)
  }
  return (
    <div className="dialog-backdrop" onMouseDown={(e) => e.target === e.currentTarget && done(null)}>
      <div className="dialog dialog-center" role="dialog" aria-label={c.title} data-testid="choice-dialog">
        <div className="dialog-title">{c.title}</div>
        <p>{c.text}</p>
        <div className="dialog-actions">
          <button onClick={() => done(null)}>{c.cancelLabel ?? 'Anuluj'}</button>
          {c.options.map((o) => (
            <button key={o.id} className={o.primary ? 'primary' : ''} onClick={() => done(o.id)} data-testid={`choice-${o.id}`}>{o.label}</button>
          ))}
        </div>
      </div>
    </div>
  )
}

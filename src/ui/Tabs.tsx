import { useState } from 'react'

export function Tabs({ tabs, initial, testId }: { tabs: { id: string; label: string; content: React.ReactNode }[]; initial?: string; testId?: string }) {
  const [active, setActive] = useState(initial ?? tabs[0]!.id)
  const cur = tabs.find((t) => t.id === active) ?? tabs[0]!
  return (
    <div className="tabs" data-testid={testId}>
      <div className="tab-bar" role="tablist">
        {tabs.map((t) => (
          <button key={t.id} role="tab" aria-selected={t.id === cur.id} className={t.id === cur.id ? 'tab active' : 'tab'} onClick={() => setActive(t.id)} data-testid={`tab-${t.id}`}>
            {t.label}
          </button>
        ))}
      </div>
      <div className="tab-body">{cur.content}</div>
    </div>
  )
}

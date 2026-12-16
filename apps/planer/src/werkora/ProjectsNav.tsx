// Werkora – menu „Projekty” w Projektowaniu (ten sam układ menu po lewej co w Czasie pracy i Wycenach):
// wszystkie projekty, nowy projekt i ostatnio używane. Lista zapisanych projektów jako osobna strona.
import { useEffect, useState, type ReactNode } from 'react'
import { useEditor } from '../store/editor'
import { askChoice } from '../ui/ChoiceDialog'
import { createNew, openStored, removeStored, useProjects, type ProjectMeta } from './projects'

const COLLAPSE_KEY = 'werkora.plan.nav-collapsed'

function Svg({ children }: { children: ReactNode }) {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {children}
    </svg>
  )
}
const FOLDER = <path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />
const PLUS = <path d="M12 5v14M5 12h14" />
const MAP = (
  <>
    <path d="M3 6l6-3 6 3 6-3v15l-6 3-6-3-6 3z" />
    <path d="M9 3v15M15 6v15" />
  </>
)
const COLLAPSE = <path d="M4 5h16v14H4zM9 5v14M15 10l-2 2 2 2" />
const EXPAND = <path d="M4 5h16v14H4zM9 5v14M13 10l2 2-2 2" />

const when = (iso: string) => new Date(iso).toLocaleString('pl-PL', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })

async function safely(fn: () => Promise<void>) {
  try {
    await fn()
  } catch (e) {
    await askChoice({ title: 'Nie udało się', text: (e as Error).message, options: [{ id: 'ok', label: 'OK', primary: true }] })
  }
}

export function ProjectsNav({ view, onView }: { view: 'projects' | 'editor'; onView: (v: 'projects' | 'editor') => void }) {
  const list = useProjects((s) => s.list)
  const loaded = useProjects((s) => s.loaded)
  const currentId = useEditor((s) => s.project.id)
  const currentName = useEditor((s) => s.project.name)
  const hasPlan = useEditor((s) => s.project.sources.length > 0)
  const [collapsed, setCollapsed] = useState(() => {
    const v = localStorage.getItem(COLLAPSE_KEY)
    // bez zapamiętanego wyboru: na wąskim ekranie (tablet w pionie) menu startuje zwinięte, żeby nie zabierać 30% szerokości
    return v === null ? window.innerWidth < 900 : v === '1'
  })
  // start: bez otwartego projektu, a z zapisanymi – od razu lista projektów
  const [started, setStarted] = useState(false)
  useEffect(() => {
    if (started || !loaded) return
    setStarted(true)
    if (!hasPlan && list.length > 0) onView('projects')
  }, [loaded, started, hasPlan, list.length, onView])

  const recent = list.slice(0, 6)
  const inList = list.some((p) => p.id === currentId)
  const item = (key: string, label: string, icon: ReactNode, active: boolean, onClick: () => void, sub?: string) => (
    <button key={key} type="button" className="wk-nav-link" data-active={active || undefined} aria-current={active ? 'page' : undefined}
      onClick={onClick} title={collapsed ? label : undefined} aria-label={collapsed ? label : undefined}
    >
      <span className="wk-nav-ico">{icon}</span>
      {!collapsed && (
        <span className="wk-nav-text">
          <span className="wk-nav-label">{label}</span>
          {sub && <span className="wk-nav-sub">{sub}</span>}
        </span>
      )}
    </button>
  )
  return (
    <nav className="wk-nav" data-collapsed={collapsed || undefined} aria-label="Menu Projektowania" data-testid="plan-nav">
      <div className="wk-nav-scroll">
        {!collapsed && <div className="wk-nav-section">Projekty</div>}
        {item('all', 'Wszystkie projekty', <Svg>{FOLDER}</Svg>, view === 'projects', () => onView('projects'))}
        {item('new', 'Nowy projekt', <Svg>{PLUS}</Svg>, false, () => void safely(async () => {
          await createNew()
          onView('editor')
        }))}
        {!collapsed && (recent.length > 0 || (hasPlan && !inList)) && <div className="wk-nav-section">Ostatnie</div>}
        {hasPlan && !inList && item('cur', currentName, <Svg>{MAP}</Svg>, view === 'editor', () => onView('editor'), 'otwarty')}
        {recent.map((p) =>
          item(p.id, p.name, <Svg>{MAP}</Svg>, view === 'editor' && p.id === currentId, () =>
            p.id === currentId ? onView('editor') : void safely(async () => {
              await openStored(p.id)
              onView('editor')
            }), p.id === currentId ? 'otwarty' : when(p.updatedAt)),
        )}
      </div>
      <button type="button" className="wk-nav-link wk-nav-collapse" onClick={() => {
        localStorage.setItem(COLLAPSE_KEY, collapsed ? '0' : '1')
        setCollapsed(!collapsed)
      }} aria-label={collapsed ? 'Rozwiń menu' : 'Zwiń menu'} title={collapsed ? 'Rozwiń menu' : undefined}
      >
        <span className="wk-nav-ico"><Svg>{collapsed ? EXPAND : COLLAPSE}</Svg></span>
        {!collapsed && <span className="wk-nav-label">Zwiń menu</span>}
      </button>
    </nav>
  )
}

/** Strona „Wszystkie projekty”: wybór zapisanego projektu albo nowy projekt. */
export function ProjectsPage({ onOpened }: { onOpened: () => void }) {
  const list = useProjects((s) => s.list)
  const currentId = useEditor((s) => s.project.id)
  const open = (p: ProjectMeta) => void safely(async () => {
    if (p.id !== currentId) await openStored(p.id)
    onOpened()
  })
  return (
    <div className="wk-projects" data-testid="projects-page">
      <div className="wk-projects-head">
        <h1>Projekty</h1>
        <button className="primary big" data-testid="projects-new" onClick={() => void safely(async () => {
          await createNew()
          onOpened()
        })}>
          + Nowy projekt
        </button>
      </div>
      {list.length === 0 ? (
        <div className="wk-projects-empty">
          <p><b>Nie masz jeszcze zapisanych projektów.</b></p>
          <p className="muted">Utwórz nowy projekt i otwórz w nim rzut budynku (PDF albo zdjęcie). Projekt zapisze się tu sam, na tym urządzeniu.</p>
        </div>
      ) : (
        <div className="wk-projects-grid">
          {list.map((p) => (
            <div key={p.id} className="wk-project" data-current={p.id === currentId || undefined}>
              <button type="button" className="wk-project-open" onClick={() => open(p)} data-testid="project-open">
                <span className="wk-project-ico"><Svg>{MAP}</Svg></span>
                <span className="wk-project-name">{p.name}</span>
                <span className="wk-project-meta">
                  {p.pages} {p.pages === 1 ? 'strona' : p.pages < 5 ? 'strony' : 'stron'} · {p.elements} elem. · {when(p.updatedAt)}
                </span>
                {p.id === currentId && <span className="wk-project-badge">otwarty</span>}
              </button>
              <button type="button" className="wk-project-del" title="Usuń z listy" aria-label={`Usuń projekt ${p.name}`}
                onClick={() => void safely(async () => {
                  const c = await askChoice({
                    title: 'Usunąć projekt z listy?',
                    text: `„${p.name}” zniknie z tego urządzenia. Pliki .planer i PDF zapisane na dysku zostają.`,
                    options: [{ id: 'del', label: 'Usuń', primary: true }],
                  })
                  if (c === 'del') await removeStored(p.id)
                })}
              >
                ×
              </button>
            </div>
          ))}
        </div>
      )}
      <p className="muted wk-projects-note">
        Projekty są zapisywane automatycznie w tej przeglądarce (działa też bez internetu). Do przeniesienia na inne
        urządzenie użyj „Zapisz” (plik .planer) albo „Eksport PDF”.
      </p>
    </div>
  )
}

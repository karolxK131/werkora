import { getEditorStore } from '../store/editor'
import { PdfLoadError, openPdf } from '../pdf/pdfjs'
import { askChoice } from './ChoiceDialog'
import { PLANER_ATTACHMENT_NAME } from '../io/planerFormat'

export const OPEN_ACCEPT = '.pdf,.planer,application/pdf'

/** Otwiera plik wskazany przez użytkownika: PDF jest importowany do bieżącego projektu, .planer otwiera projekt. */
export async function openFiles(files: Iterable<File>): Promise<void> {
  const st = getEditorStore().getState()
  for (const f of files) {
    const bytes = new Uint8Array(await f.arrayBuffer())
    try {
      if (/\.planer$/i.test(f.name)) {
        const { openProjectFile } = await import('../io/projectFile')
        await openProjectFile(f.name, bytes)
      } else if (/\.pdf$/i.test(f.name) || f.type === 'application/pdf') {
        const embedded = await embeddedProject(bytes)
        if (embedded) {
          const choice = await askChoice({
            title: 'Ten PDF zawiera projekt Planer Instalacji',
            text: `Plik ${f.name} został wyeksportowany z programu i zawiera edytowalne dane projektu.`,
            options: [
              { id: 'project', label: 'Otwórz projekt do edycji', primary: true },
              { id: 'import', label: 'Importuj jako zwykły rzut' },
            ],
          })
          if (choice === 'project') {
            const { openProjectBytes } = await import('../io/projectFile')
            await openProjectBytes(f.name, embedded)
            continue
          }
          if (choice !== 'import') continue
        }
        await st.importPdf(f.name, bytes)
      } else {
        st.setStatus(`Nieobsługiwany typ pliku: ${f.name}`)
      }
    } catch (e) {
      const msg = e instanceof PdfLoadError ? e.message : `Nie udało się otworzyć ${f.name}: ${(e as Error).message}`
      st.setStatus(msg)
      console.error(e)
    }
  }
}

export function pickFiles(): Promise<File[]> {
  return new Promise((resolve) => {
    const input = document.createElement('input')
    input.type = 'file'
    input.accept = OPEN_ACCEPT
    input.multiple = true
    input.setAttribute('data-testid', 'file-input')
    input.style.display = 'none'
    input.onchange = () => {
      resolve(Array.from(input.files ?? []))
      input.remove()
    }
    document.body.appendChild(input)
    input.click()
  })
}

async function embeddedProject(bytes: Uint8Array): Promise<Uint8Array | null> {
  const h = await openPdf(bytes)
  try {
    return (await h.attachments())[PLANER_ATTACHMENT_NAME] ?? null
  } finally {
    await h.destroy()
  }
}

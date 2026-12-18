import { getEditorStore } from '../store/editor'
import { buildReport, type ReportScope } from '../reports/summary'
import { reportToCsv } from '../reports/csv'
import { exportProjectPdf, exportReportPdf } from './pdfExport'
import { loadFonts } from './fonts'
import { safeFileName, saveFile } from './download'
import { currentPlanerBytes } from './projectFile'
import { buildBoardDiagram } from '../reports/boardDiagram'
import { boardPdf } from './boardPdf'
import { embedFonts } from './pdfExport'

const st = () => getEditorStore().getState()

export interface PdfExportChoice {
  includeReport: boolean
  embedProject: boolean
}

export async function exportPdf(choice: PdfExportChoice = { includeReport: true, embedProject: true }) {
  const s = st()
  if (!s.project.pageOrder.length) {
    s.setStatus('Brak stron do eksportu – zaimportuj PDF.')
    return
  }
  s.setStatus('Eksport PDF…')
  try {
    const sources = Object.fromEntries(Object.entries(s.sources).map(([id, x]) => [id, x.bytes]))
    const bytes = await exportProjectPdf(s.project, sources, await loadFonts(), {
      projectName: s.project.name,
      report: choice.includeReport ? buildReport(s.project) : undefined,
      planerAttachment: choice.embedProject ? currentPlanerBytes() : undefined,
    })
    const ok = await saveFile(`${safeFileName(s.project.name)} – instalacja elektryczna.pdf`, bytes, 'application/pdf', '.pdf', 'Dokument PDF')
    if (ok) s.setStatus(`Wyeksportowano PDF (${(bytes.byteLength / 1024 / 1024).toFixed(1)} MB)`)
  } catch (e) {
    console.error(e)
    s.setStatus(`Eksport PDF nie powiódł się: ${(e as Error).message}`)
  }
}

export async function exportReportCsv(scope: ReportScope) {
  const s = st()
  const csv = reportToCsv(buildReport(s.project, scope), s.project.name)
  if (await saveFile(`${safeFileName(s.project.name)} – zestawienie.csv`, csv, 'text/csv', '.csv', 'Plik CSV')) s.setStatus('Wyeksportowano zestawienie CSV')
}

export async function exportReportAsPdf(scope: ReportScope) {
  const s = st()
  try {
    const bytes = await exportReportPdf(buildReport(s.project, scope), s.project.name, await loadFonts())
    if (await saveFile(`${safeFileName(s.project.name)} – zestawienie.pdf`, bytes, 'application/pdf', '.pdf', 'Dokument PDF')) s.setStatus('Wyeksportowano zestawienie PDF')
  } catch (e) {
    s.setStatus(`Eksport zestawienia nie powiódł się: ${(e as Error).message}`)
  }
}

export async function exportBoardPdf() {
  const s = st()
  try {
    const fb = await loadFonts()
    const bytes = await boardPdf(buildBoardDiagram(s.project), (doc) => embedFonts(doc, fb), s.project.name)
    if (await saveFile(`${safeFileName(s.project.name)} – schemat rozdzielnicy.pdf`, bytes, 'application/pdf', '.pdf', 'Dokument PDF')) s.setStatus('Wyeksportowano schemat rozdzielnicy')
  } catch (e) {
    s.setStatus(`Eksport schematu nie powiódł się: ${(e as Error).message}`)
  }
}

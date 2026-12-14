import * as pdfjs from 'pdfjs-dist'
import workerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url'
import { extractSegments, type StyledSegment } from './vectorSegments'
import type { PdfDocumentHandle, PdfPageInfo, RenderJob, RenderRegion } from './types'

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl

export class PdfLoadError extends Error {
  constructor(
    message: string,
    readonly reason: 'password' | 'invalid' | 'unknown',
  ) {
    super(message)
  }
}

/**
 * Otwiera PDF z bajtów. Bajty są kopiowane, bo pdf.js przejmuje (transferuje) bufor do workera,
 * a oryginał musi pozostać nienaruszony w projekcie.
 */
export async function openPdf(bytes: Uint8Array, password?: string): Promise<PdfDocumentHandle> {
  const task = pdfjs.getDocument({ data: bytes.slice(), password })
  let doc: pdfjs.PDFDocumentProxy
  try {
    doc = await task.promise
  } catch (e) {
    const name = (e as { name?: string }).name
    if (name === 'PasswordException') throw new PdfLoadError('Dokument jest chroniony hasłem.', 'password')
    if (name === 'InvalidPDFException') throw new PdfLoadError('Plik nie jest poprawnym dokumentem PDF.', 'invalid')
    throw new PdfLoadError(`Nie udało się otworzyć PDF: ${(e as Error).message}`, 'unknown')
  }
  const pages: PdfPageInfo[] = []
  for (let i = 0; i < doc.numPages; i++) {
    const page = await doc.getPage(i + 1)
    const vp = page.getViewport({ scale: 1 })
    const [x0, y0, x1, y1] = page.view
    pages.push({ index: i, width: vp.width, height: vp.height, rotate: page.rotate, box: [x0!, y0!, x1!, y1!] })
  }
  return new PdfjsDocument(doc, pages, () => task.destroy())
}

class PdfjsDocument implements PdfDocumentHandle {
  constructor(
    private readonly doc: pdfjs.PDFDocumentProxy,
    readonly pages: PdfPageInfo[],
    private readonly destroyTask: () => Promise<void>,
  ) {}

  get pageCount() {
    return this.pages.length
  }

  render(pageIndex: number, canvas: HTMLCanvasElement, scale: number, region?: RenderRegion): RenderJob {
    let cancelled = false
    let task: ReturnType<pdfjs.PDFPageProxy['render']> | null = null
    const promise = (async () => {
      const page = await this.doc.getPage(pageIndex + 1)
      if (cancelled) return
      const viewport = page.getViewport({ scale })
      const r = region ?? { x: 0, y: 0, width: viewport.width / scale, height: viewport.height / scale }
      canvas.width = Math.max(1, Math.round(r.width * scale))
      canvas.height = Math.max(1, Math.round(r.height * scale))
      task = page.render({
        canvas,
        viewport,
        transform: [1, 0, 0, 1, -r.x * scale, -r.y * scale],
        background: 'white',
      })
      try {
        await task.promise
      } catch (e) {
        if ((e as { name?: string }).name === 'RenderingCancelledException') return
        throw e
      }
    })()
    return {
      promise,
      cancel: () => {
        cancelled = true
        task?.cancel()
      },
    }
  }

  async lineSegments(pageIndex: number): Promise<StyledSegment[]> {
    const page = await this.doc.getPage(pageIndex + 1)
    const vp = page.getViewport({ scale: 1 })
    const list = await page.getOperatorList()
    const O = pdfjs.OPS
    return extractSegments(list.fnArray, list.argsArray, vp.transform as unknown as [number, number, number, number, number, number], {
      save: O.save,
      restore: O.restore,
      transform: O.transform,
      constructPath: O.constructPath,
      paintFormXObjectBegin: O.paintFormXObjectBegin,
      paintFormXObjectEnd: O.paintFormXObjectEnd,
      setLineWidth: O.setLineWidth,
      setDash: O.setDash,
      fill: [O.fill, O.eoFill],
    })
  }

  async attachments() {
    // pdf.js 6: lista załączników to Map, treść pobierana osobno
    const list = await this.doc.getAttachments()
    const out: Record<string, Uint8Array> = {}
    if (!list) return out
    for (const id of list.keys()) {
      const content = await this.doc.getAttachmentContent(id)
      if (content) out[id] = content
    }
    return out
  }

  async destroy() {
    await this.destroyTask()
  }
}

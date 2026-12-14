export interface PdfPageInfo {
  index: number
  /** rozmiar w przestrzeni strony (pt, po /Rotate) */
  width: number
  height: number
  /** /Rotate strony */
  rotate: number
  /** CropBox [x0, y0, x1, y1] w przestrzeni użytkownika PDF */
  box: [number, number, number, number]
}

export interface RenderRegion {
  /** prostokąt w przestrzeni strony (pt) */
  x: number
  y: number
  width: number
  height: number
}

export interface RenderJob {
  promise: Promise<void>
  cancel(): void
}

/** Abstrakcja renderera PDF – pozwala wymienić pdf.js na PDFium bez zmian w reszcie aplikacji. */
export interface PdfDocumentHandle {
  readonly pageCount: number
  readonly pages: PdfPageInfo[]
  /** Renderuje region strony do canvas w skali `scale` pikseli na punkt. */
  render(pageIndex: number, canvas: HTMLCanvasElement, scale: number, region?: RenderRegion): RenderJob
  /** proste odcinki rysunku wektorowego strony (pt, przestrzeń strony) – do przyciągania do ścian; brak = rysunek rastrowy */
  lineSegments?(pageIndex: number): Promise<import('../geometry/walls').Segment[]>
  /** załączniki osadzone w PDF (nazwa -> bajty) */
  attachments(): Promise<Record<string, Uint8Array>>
  destroy(): Promise<void>
}

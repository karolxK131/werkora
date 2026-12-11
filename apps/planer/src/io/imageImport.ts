/**
 * Import zdjęć i skanów (JPG, PNG, WebP) jako stron planu.
 *
 * Obraz zamieniamy przy imporcie na jednostronicowy PDF (obraz na całą stronę), więc dalej działa
 * wszystko, co dla zwykłych rzutów: renderowanie, kalibracja skali, symbole, eksport PDF i zapis .planer
 * (źródło przechowujemy tak jak każdy PDF). 1 px obrazu = 1 pt strony – rzeczywistą skalę i tak ustala
 * kalibracja z dwóch punktów.
 */

export const IMAGE_EXT = /\.(jpe?g|png|webp)$/i
export const IMAGE_MIME = /^image\/(jpeg|png|webp)$/

/** Najdłuższy bok obrazu po imporcie (px). Większe zdjęcia są zmniejszane – i tak wystarcza do pracy, a plik jest lżejszy. */
export const MAX_IMAGE_SIDE = 6000

export function isImageFile(f: { name: string; type: string }): boolean {
  return IMAGE_EXT.test(f.name) || IMAGE_MIME.test(f.type)
}

/** Rozmiar obrazu po ewentualnym zmniejszeniu (zachowane proporcje, wynik w całych px). */
export function fitImageSize(width: number, height: number, maxSide = MAX_IMAGE_SIDE): { width: number; height: number; scaled: boolean } {
  const k = Math.min(1, maxSide / Math.max(width, height))
  return { width: Math.max(1, Math.round(width * k)), height: Math.max(1, Math.round(height * k)), scaled: k < 1 }
}


/**
 * Dekoduje obraz (z uwzględnieniem orientacji EXIF ze zdjęć telefonu), w razie potrzeby zmniejsza
 * i zwraca bajty jednostronicowego PDF.
 */
export async function imageToPdf(file: Blob & { name?: string }): Promise<Uint8Array> {
  let bitmap: ImageBitmap
  try {
    bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' })
  } catch {
    throw new Error('Nie udało się odczytać obrazu. Obsługiwane formaty: JPG, PNG, WebP.')
  }
  const size = fitImageSize(bitmap.width, bitmap.height)
  const canvas = document.createElement('canvas')
  canvas.width = size.width
  canvas.height = size.height
  const ctx = canvas.getContext('2d')!
  ctx.fillStyle = '#fff' // przezroczystość PNG na białym tle, jak na papierze
  ctx.fillRect(0, 0, size.width, size.height)
  ctx.imageSmoothingQuality = 'high'
  ctx.drawImage(bitmap, 0, 0, size.width, size.height)
  bitmap.close()
  // zdjęcia -> JPEG (mały plik); PNG (rysunki, zrzuty, skany kreskowe) zostaje bezstratny
  const png = /png$/i.test(file.type) || /\.png$/i.test(file.name ?? '')
  const blob = await new Promise<Blob>((resolve, reject) =>
    canvas.toBlob((b) => (b ? resolve(b) : reject(new Error('Nie udało się przetworzyć obrazu.'))), png ? 'image/png' : 'image/jpeg', 0.9),
  )
  const imgBytes = new Uint8Array(await blob.arrayBuffer())
  const { PDFDocument } = await import('@cantoo/pdf-lib')
  const doc = await PDFDocument.create()
  doc.setTitle(file.name ?? 'Zdjęcie')
  doc.setCreator('Planer Instalacji')
  doc.setProducer('Planer Instalacji')
  const img = png ? await doc.embedPng(imgBytes) : await doc.embedJpg(imgBytes)
  const page = doc.addPage([size.width, size.height])
  page.drawImage(img, { x: 0, y: 0, width: size.width, height: size.height })
  return doc.save({ useObjectStreams: true })
}

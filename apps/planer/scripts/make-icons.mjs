// Generuje ikony PNG aplikacji (PWA) z plików SVG w public/icons. Uruchom: npm run icons
import { chromium } from '@playwright/test'
import { readFile } from 'node:fs/promises'
import path from 'node:path'

const dir = path.join(import.meta.dirname, '..', 'public', 'icons')
const jobs = [
  ['icon.svg', 'icon-192.png', 192],
  ['icon.svg', 'icon-512.png', 512],
  ['icon-maskable.svg', 'icon-maskable-512.png', 512],
  ['icon-maskable.svg', 'apple-touch-icon.png', 180],
]
const browser = await chromium.launch(process.env.PW_CHROME_PATH ? { executablePath: process.env.PW_CHROME_PATH } : {})
const page = await browser.newPage()
for (const [src, out, size] of jobs) {
  const svg = await readFile(path.join(dir, src), 'utf8')
  await page.setViewportSize({ width: size, height: size })
  await page.setContent(`<style>html,body{margin:0;background:transparent}svg{display:block;width:${size}px;height:${size}px}</style>${svg}`)
  await page.locator('svg').screenshot({ path: path.join(dir, out), omitBackground: true })
  console.log(out)
}
await browser.close()

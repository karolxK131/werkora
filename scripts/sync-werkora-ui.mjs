// Kopiuje wspólne komponenty Werkora (packages/werkora-ui) do aplikacji.
// node scripts/sync-werkora-ui.mjs          – kopiuje
// node scripts/sync-werkora-ui.mjs --check  – kończy się błędem, gdy kopia różni się od źródła (CI)
import { readFileSync, writeFileSync, mkdirSync, existsSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = join(dirname(fileURLToPath(import.meta.url)), '..')
const FILES = ['ModuleSwitcher.tsx', 'WerkoraHeader.tsx']
const TARGETS = ['apps/wyceny/frontend/src/werkora', 'apps/czas/frontend/src/werkora', 'apps/planer/src/werkora']
const check = process.argv.includes('--check')
let bad = 0
for (const t of TARGETS) {
  for (const f of FILES) {
    const src = readFileSync(join(root, 'packages/werkora-ui', f), 'utf8')
    const dst = join(root, t, f)
    if (check) {
      if (!existsSync(dst) || readFileSync(dst, 'utf8') !== src) {
        console.error(`Różni się od źródła: ${t}/${f} – uruchom node scripts/sync-werkora-ui.mjs`)
        bad++
      }
    } else {
      mkdirSync(dirname(dst), { recursive: true })
      writeFileSync(dst, src)
    }
  }
}
process.exit(bad ? 1 : 0)

// Wtyczka Vite: po zbudowaniu tworzy dist/sw.js z listą wszystkich plików programu do pracy offline.
import { createHash } from 'node:crypto'
import { readFile, readdir, writeFile } from 'node:fs/promises'
import path from 'node:path'

const SKIP = /(^|\/)(sw\.js|.*\.map|LICENSE.*)$/

async function walk(dir, base = dir) {
  const out = []
  for (const ent of await readdir(dir, { withFileTypes: true })) {
    const p = path.join(dir, ent.name)
    if (ent.isDirectory()) out.push(...(await walk(p, base)))
    else out.push(path.relative(base, p).split(path.sep).join('/'))
  }
  return out
}

export function pwaServiceWorker() {
  let outDir = 'dist'
  return {
    name: 'planer-pwa-sw',
    apply: 'build',
    configResolved(cfg) {
      outDir = path.resolve(cfg.root, cfg.build.outDir)
    },
    async closeBundle() {
      const files = (await walk(outDir)).filter((f) => !SKIP.test(f)).sort()
      const hash = createHash('sha256')
      for (const f of files) hash.update(f).update(await readFile(path.join(outDir, f)))
      const version = hash.digest('hex').slice(0, 12)
      const precache = ['./', ...files.map((f) => `./${f}`)]
      const tpl = await readFile(path.join(import.meta.dirname, 'sw-template.js'), 'utf8')
      const sw = tpl.replace("'__VERSION__'", JSON.stringify(version)).replace('__PRECACHE__', JSON.stringify(precache, null, 2))
      await writeFile(path.join(outDir, 'sw.js'), sw)
      console.log(`sw.js: ${files.length} plików, wersja ${version}`)
    },
  }
}

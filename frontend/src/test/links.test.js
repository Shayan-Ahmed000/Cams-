import { describe, it, expect } from 'vitest'
import fs from 'node:fs'
import path from 'node:path'

const SRC = path.resolve(__dirname, '..')
const walk = (d) => fs.readdirSync(d, { withFileTypes: true }).flatMap((e) =>
  e.isDirectory() ? walk(path.join(d, e.name)) : /\.(jsx?|css)$/.test(e.name) && !/\.test\./.test(e.name) ? [path.join(d, e.name)] : [])
const files = walk(SRC)
const app = fs.readFileSync(path.join(SRC, 'App.jsx'), 'utf8')

// route patterns declared in App.jsx (nested <Route path="x"> under /dashboard are prefixed)
const top = [...app.matchAll(/<Route\s+path="([^"]+)"/g)].map((m) => m[1])
const dash = app.includes('path="/dashboard"') ? top.filter((p) => !p.startsWith('/') && p !== '*') : []
const known = new Set(top.filter((p) => p.startsWith('/')).concat(dash.map((p) => `/dashboard/${p}`), ['/dashboard']))
const matches = (url) => [...known].some((k) => new RegExp('^' + k.replace(/:[^/]+/g, '[^/]+') + '/?$').test(url))

describe('internal links', () => {
  const urls = []
  for (const f of files) {
    const t = fs.readFileSync(f, 'utf8')
    for (const m of t.matchAll(/(?:\bto|\bhref)=["'](\/[A-Za-z0-9/_-]*)["']|navigate\(["'](\/[A-Za-z0-9/_-]*)["']/g)) urls.push([path.relative(SRC, f), m[1] || m[2]])
  }
  it('finds links to check', () => expect(urls.length).toBeGreaterThan(20))
  it('every hard-coded internal link points at a declared route', () => {
    const broken = urls.filter(([, u]) => u !== '/' && !matches(u))
    expect(broken).toEqual([])
  })
})

describe('stale references', () => {
  const all = files.map((f) => [f, fs.readFileSync(f, 'utf8')])
  it('no tokens are read from localStorage outside the auth session module', () => {
    const offenders = all.filter(([f, t]) => /localStorage/.test(t) && !/authSession\.js|AuthContext\.jsx/.test(f))
    expect(offenders.map(([f]) => path.relative(SRC, f))).toEqual([])
  })
  it('no dangerouslySetInnerHTML / eval / document.write (XSS sinks)', () => {
    const offenders = all.filter(([, t]) => /dangerouslySetInnerHTML|\beval\(|document\.write\(|new Function\(/.test(t))
    expect(offenders.map(([f]) => path.relative(SRC, f))).toEqual([])
  })
  it('no hard-coded localhost API URLs', () => {
    expect(all.filter(([, t]) => /https?:\/\/(localhost|127\.0\.0\.1):8000/.test(t)).map(([f]) => path.relative(SRC, f))).toEqual([])
  })
})

import { describe, it, expect } from 'vitest'
import fs from 'node:fs'
import path from 'node:path'

const root = path.resolve(__dirname, '../..')
const read = (p) => fs.readFileSync(path.join(root, p), 'utf8')
const REQUIRED = ['X-Content-Type-Options: nosniff', 'X-Frame-Options: DENY', 'Referrer-Policy:', 'Content-Security-Policy:']

describe('frontend host security headers', () => {
  it('public/_headers (Netlify / Cloudflare Pages) sets the security headers', () => {
    const h = read('public/_headers')
    for (const r of REQUIRED) expect(h).toContain(r)
    expect(h).toContain("frame-ancestors 'none'")
    expect(h).toContain('https://accounts.google.com')          // Google sign-in must keep working under the CSP
  })

  it('vercel.json sets the same headers and keeps SPA rewrites', () => {
    const cfg = JSON.parse(read('vercel.json'))
    const keys = cfg.headers[0].headers.map((x) => x.key)
    for (const k of ['X-Content-Type-Options', 'X-Frame-Options', 'Referrer-Policy', 'Content-Security-Policy']) expect(keys).toContain(k)
    expect(cfg.rewrites[0].destination).toBe('/index.html')
  })
})

describe('fonts and bundling config', () => {
  it('tailwind + design tokens declare system font fallbacks (works offline)', () => {
    for (const f of ['tailwind.config.js', 'src/styles/design-tokens.css', 'index.html']) {
      const t = read(f)
      expect(t, f).toMatch(/system-ui/)
      expect(t, f).toMatch(/sans-serif/)
    }
  })

  it('App.jsx lazy-loads every page (code splitting)', () => {
    const app = read('src/App.jsx')
    expect(app).toContain("lazy(() => import('./pages/dashboard/Finance'))")
    expect(app).toContain('<Suspense')
    expect(app).not.toMatch(/^import (Home|Login|Overview|Finance|Players|Matches) from/m)
  })
})

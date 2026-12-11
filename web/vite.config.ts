import { defineConfig, type Plugin } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { fileURLToPath } from 'node:url'
import { execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'

// Standalone Vite config for the GPS Time web UI (served by the Pi).
// No Figma Make plugins, no site.json, no analytics or other external calls:
// the built app must work with no Internet connection.
//
// Dev/preview servers bind to loopback by default. Set GTP_WEB_HOST
// (e.g. 0.0.0.0) only to deliberately expose a dev server on the LAN.
const host = process.env.GTP_WEB_HOST || '127.0.0.1'
const port = parseInt(process.env.PORT || '5173', 10)
// Dev only: forward /api to a station or the Python demo (scripts/run-demo.ps1).
// Loopback by default; the built app is served by the station itself at /app/.
const apiTarget = process.env.GTP_API_TARGET || 'http://127.0.0.1:8080'

// UI version, read from the git tag at build time (same rule as gps_time_pi/version.py):
// GTP_VERSION overrides; otherwise `git describe`; 'unknown' without a reachable v* tag.
function uiVersion(): string {
  if (process.env.GTP_VERSION) return process.env.GTP_VERSION.replace(/^v(?=\d)/, '')
  try {
    const out = execFileSync('git', ['describe', '--tags', '--match', 'v[0-9]*', '--dirty'],
      { cwd: fileURLToPath(new URL('.', import.meta.url)), encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] })
    return out.trim().replace(/^v(?=\d)/, '') || 'unknown'
  } catch {
    return 'unknown'
  }
}

const version = uiVersion()

// dist/version.txt: the version this UI was built from. tools/build_bundles.py
// refuses to ship a dist built from another commit than the bundle.
const versionFile: Plugin = {
  name: 'gtp-version-file',
  generateBundle() {
    this.emitFile({ type: 'asset', fileName: 'version.txt', source: version + '\n' })
  },
}

// Only the built shell is listed. The worker never stores station API data.
const offlineShell: Plugin = {
  name: 'gtp-offline-shell',
  apply: 'build',
  enforce: 'post',
  generateBundle(_options, bundle) {
    const files = [
      'index.html', 'favicon.svg', 'app.webmanifest', 'app-icon-192.png', 'app-icon-512.png',
      ...Object.keys(bundle).filter(name => name.startsWith('assets/')).sort(),
    ]
    const hash = createHash('sha256')
    for (const name of files) {
      const item = bundle[name]
      if (item) {
        hash.update(item.type === 'chunk' ? item.code : item.source)
      } else {
        hash.update(readFileSync(new URL(`./public/${name}`, import.meta.url)))
      }
    }
    const worker = readFileSync(new URL('./src/service-worker.js', import.meta.url), 'utf8')
    const key = hash.update(worker).digest('hex')
    this.emitFile({ type: 'asset', fileName: 'app-shell.json', source: JSON.stringify({ key, files }) })
    this.emitFile({ type: 'asset', fileName: 'service-worker.js', source: worker.replace('__GTP_SHELL_KEY__', key) })
  },
}

export default defineConfig(({ mode }) => ({
  base: './',
  define: { __GTP_UI_VERSION__: JSON.stringify(version) },
  build: {
    sourcemap: mode === 'development' ? 'inline' : false,
    // Never inline assets as data: URIs. The station's CSP allows fonts and
    // images from 'self' only (gps_time_pi/security.py).
    assetsInlineLimit: 0,
  },
  plugins: [react(), tailwindcss(), versionFile, offlineShell],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: { host, port, strictPort: true, proxy: { '/api': { target: apiTarget, changeOrigin: false } } },
  preview: { host, port },
}))

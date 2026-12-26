// Boots the vendored `pkg/ui/web` browser host against the zero-import Wasm app.
import { inject } from '@vercel/analytics'
import { revealCrawlableSummary, start } from './host.js'

inject()

function reportStartupError(err) {
  const errorEl = document.getElementById('error')
  if (errorEl) {
    errorEl.hidden = false
    errorEl.textContent = err?.message ?? String(err)
  }
  const status = document.getElementById('status')
  if (status) status.textContent = 'Preview unavailable'
}

const params = new URLSearchParams(location.search)
const wasm = params.get('wasm') || '/app.wasm'

// Start downloading Geist weights without blocking boot; host.js repaints on `loadingdone`.
if (document.fonts?.load) {
  Promise.allSettled([
    document.fonts.load('300 14px "Geist"'),
    document.fonts.load('400 14px "Geist"'),
    document.fonts.load('500 14px "Geist"'),
    document.fonts.load('600 14px "Geist"'),
    document.fonts.load('700 14px "Geist"'),
    document.fonts.load('400 14px "Geist Mono"'),
  ])
}

start({ wasm }).catch(err => {
  revealCrawlableSummary()
  reportStartupError(err)
})

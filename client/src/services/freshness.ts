/**
 * Slate tells browsers to keep every page for a year, so a returning visitor could stay on an old
 * version. On start, compare this page's script with the live one and reload once if they differ.
 */
const KEY = 'eventhub.reloaded-for'
const entry = (html: string) => html.match(/\/assets\/index-[\w-]+\.js/)?.[0]

async function reloadOnce(reason: string) {
  try {
    if (sessionStorage.getItem(KEY) === reason) return
    sessionStorage.setItem(KEY, reason)
  } catch {
    return // without storage a reload could repeat forever
  }
  await fetch(location.href, { cache: 'reload' }) // replaces the browser's saved copy
  location.reload()
}

export function keepFresh() {
  if (import.meta.env.DEV) return
  const mine = entry(document.documentElement.innerHTML)
  fetch('/', { cache: 'no-cache' })
    .then(async (response) => {
      const live = response.ok ? entry(await response.text()) : undefined
      if (mine && live && live !== mine) await reloadOnce(live)
    })
    .catch(() => undefined) // offline: keep what we have
  // A page part that no longer exists after an update.
  window.addEventListener('vite:preloadError', () => void reloadOnce(`part:${mine}`).catch(() => undefined))
}

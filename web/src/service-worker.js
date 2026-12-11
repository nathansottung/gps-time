const scope = new URL(self.registration.scope)
const prefix = `gps-time-shell:${scope.href}:`
const shell = new URL('index.html', scope)
const staticPath = /^(favicon\.svg|app\.webmanifest|app-icon-(192|512)\.png|assets\/[\w.-]+)$/
const key = "__GTP_SHELL_KEY__"
const current = prefix + key

self.addEventListener('install', event => {
  event.waitUntil((async () => {
    const data = await fetch(new URL('app-shell.json', scope), { cache: 'no-store' }).then(response => {
      if (!response.ok) throw new Error('App shell manifest is unavailable')
      return response.json()
    })
    if (data.key !== key || !Array.isArray(data.files) || !data.files.includes('index.html') ||
        data.files.some(path => typeof path !== 'string' || (path !== 'index.html' && !staticPath.test(path)))) {
      throw new Error('Invalid app shell manifest')
    }
    const cache = await caches.open(current)
    try {
      await cache.addAll(data.files.map(path => new URL(path, scope)))
    } catch (error) {
      await caches.delete(current)
      throw error
    }
  })())
})

self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    for (const name of await caches.keys()) {
      if (name.startsWith(prefix) && name !== current) await caches.delete(name)
    }
    await self.clients.claim()
  })())
})

async function cached(request) {
  return (await caches.open(current)).match(request, { ignoreVary: true })
}

self.addEventListener('fetch', event => {
  const request = event.request
  const url = new URL(request.url)
  if (request.method !== 'GET' || url.origin !== scope.origin || !url.pathname.startsWith(scope.pathname)) return

  const relative = url.pathname.slice(scope.pathname.length)
  if (request.mode === 'navigate' && (relative === '' || relative === 'index.html')) {
    event.respondWith(fetch(request).catch(async () => (await cached(shell)) || Response.error()))
  } else if (!url.search && staticPath.test(relative)) {
    event.respondWith(cached(request).then(response => response || fetch(request)))
  }
})

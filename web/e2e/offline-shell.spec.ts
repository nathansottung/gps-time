import { expect, test } from '@playwright/test'

test('cached app shell starts offline without storing station API data', async ({ page, context }) => {
  await page.goto('./?source=demo')
  await expect(page.getByRole('heading', { name: 'Overview', exact: true })).toBeVisible()
  await page.evaluate(async () => { await navigator.serviceWorker.ready })
  await expect.poll(() => page.evaluate(() => Boolean(navigator.serviceWorker.controller))).toBe(true)
  const paths = await page.evaluate(async () => {
    const names = await caches.keys()
    return (await Promise.all(names.map(async name => {
      return (await (await caches.open(name)).keys()).map(request => new URL(request.url).pathname)
    }))).flat()
  })
  expect(paths.some(path => path.endsWith('/index.html'))).toBe(true)
  expect(paths.some(path => path.includes('/api/'))).toBe(false)
  await context.setOffline(true)
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Overview', exact: true })).toBeVisible()
})

test('the clock can enter and leave kiosk full screen', async ({ page }) => {
  await page.goto('./?source=demo')
  await page.getByRole('button', { name: 'Full-screen clock' }).click()
  await expect(page.getByRole('button', { name: 'Exit full screen' })).toBeVisible()
  await page.getByRole('button', { name: 'Exit full screen' }).click()
  await expect(page.getByRole('button', { name: 'Full-screen clock' })).toBeVisible()
})

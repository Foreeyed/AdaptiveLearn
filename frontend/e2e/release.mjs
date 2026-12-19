import assert from 'node:assert/strict'
import { chromium } from 'playwright-core'

const port = Number(process.env.DEMO_PORT)
assert(port >= 1024 && port <= 65535 && process.env.QA_PROJECT?.startsWith('adaptive-qa-'))
const origin = 'http://127.0.0.1:' + port
const browser = await chromium.launch({ channel: process.env.CHROME_CHANNEL || 'chrome', headless: true })
let page
const errors = []
const label = (t) => page.getByText(t, { exact: true })
const click = (t) => label(t).click()
const input = (n) => page.locator('[name="' + n + '"]')
async function see(t) {
  await page.getByText(t).first().waitFor()
  assert(await page.evaluate(() => document.body.scrollWidth <= innerWidth), 'horizontal overflow')
}
async function timed(name, action, ready) {
  const start = performance.now()
  await action()
  await see(ready)
  console.log(name, 'ms', Math.round(performance.now() - start))
}
async function login(role, width) {
  page = await browser.newPage({ viewport: { width, height: 820 } })
  page.setDefaultTimeout(10000)
  page.on('pageerror', (e) => errors.push(e.name))
  page.on('dialog', (d) => d.accept())
  await page.goto(origin)
  await input('email').fill(role + '@example.com')
  await input('password').fill(process.env.DEMO_PASSWORD)
  const start = performance.now()
  await page.locator('button.primary').click()
  await see('Здравствуйте')
  console.log(role, 'login to dashboard ms', Math.round(performance.now() - start))
  return page
}
async function answer(count, skipEven = false) {
  for (let i = 0; i < count; i++) {
    await see('Вопрос ' + (i + 1) + ' из ' + count)
    const section = page.locator('section').filter({ has: page.locator('label.tick') })
    const body = await section.innerText()
    if (!skipEven || !body.includes('Какое число чётное')) {
      for (let j = 0; j < (body.includes('Несколько ответов') ? 2 : 1); j++) {
        await Promise.all([
          page.waitForResponse(
            (r) => r.request().method() === 'PUT' && r.url().includes('/answers/') && r.ok(),
          ),
          section.locator('label.tick').nth(j).click(),
        ])
        await see('Ответ сохранён')
      }
    }
    if (i < count - 1) await click('Далее')
  }
  await click('Отправить ответы')
  await see('Верных ответов')
}
const topic = () => page.locator('.topic-label').filter({ hasText: 'Чётность' }).click()
try {
  const teacher = await login('teacher', 1280)
  await click('Работы')
  await click('Коды')
  await input('expires_at').fill(new Date(Date.now() + 3 * 86400000).toISOString().slice(0, 16))
  await click('Создать код')
  const code = await page.locator('.issued b').innerText()
  const student = await login('guest', 360)
  await see('Пока нет активных дисциплин')
  await click('Подключиться по коду')
  await input('code').fill(code)
  await click('Подключиться')
  await timed('diagnostic', () => click('Диагностика · начать'), 'Вопрос 1 из 5')
  await answer(5, true)
  await click('← К тестированию')
  await click('Обзор')
  await see('Освоено 100%')
  await see('Сначала освойте обязательные темы')
  assert.equal(await label('Экзамен · начать').count(), 0)
  await timed('plan', () => click('Открыть траекторию'), 'Чётность')
  assert.equal(await label('Карта').count(), 0)
  await topic()
  await see('Промежуточный тест · начать')
  const url = page.url()
  await page.reload()
  await click('Материалы')
  await click('Чётность · Основы')
  await see('Чётные числа делятся')
  await click('Задания')
  await click('Чётность · Объяснение')
  await input('answer').fill('8 делится на 2 без остатка.')
  await click('Отправить на проверку')
  await see('На проверке')
  page = teacher
  await click('Работы')
  await page.locator('summary').filter({ hasText: 'Чётность' }).click()
  await see('8 делится на 2')
  await input('comment').fill('Верное объяснение')
  await page.locator('select').selectOption('yes')
  await input('score').fill('96')
  await click('Сохранить решение')
  await see('Нет работ для проверки')
  page = student
  await page.goto(url)
  await click('Задания')
  await click('Чётность · Объяснение')
  await see('Оценка 96')
  await click('Промежуточный тест · начать')
  await answer(2)
  await click('← К тестированию')
  await click('Обзор')
  await timed('exam', () => click('Экзамен · начать'), 'Отвечено 0 из 5')
  await click('← К тестированию')
  await click('Продолжить →')
  await answer(5)
  await see('Экзамен сдан. Дисциплина завершена.')
  await click('← К тестированию')
  await click('Траектория')
  await see('Режим повторения')
  await topic()
  await click('Промежуточный тест · начать')
  await click('Отправить ответы')
  await see('Верных ответов')
  await click('← К тестированию')
  await click('Траектория')
  await see('Нужно повторить')
  await see('Режим повторения')
  assert.equal(await label('Экзамен · начать').count(), 0)
  await click('Результат экзамена →')
  await see('Экзамен сдан')
  await page.goto(origin + '/admin/users')
  await see('403')
  await login('admin', 1280)
  await page.locator('.catalog').getByText('Преподаватели').click()
  await see('teacher@example.com')
  assert.deepEqual(errors, [])
  console.log('E2E PASS: join, 100% blocked, practice, review, mastery, exam, repeat')
} catch (error) {
  console.error(new URL(page.url()).pathname)
  throw error
} finally {
  await browser.close()
}

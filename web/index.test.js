import assert from 'node:assert/strict'
import { register } from 'node:module'
import { test } from 'node:test'

// 检查时不装 eavekit-web，给最小的替身。认不认得由框架那边拿真的再查一遍
const stub = 'data:text/javascript,' + encodeURIComponent('export const definePlugin = x => x')
register('data:text/javascript,' + encodeURIComponent(`export const resolve = (name, at, next) => name === 'eavekit-web' ? { url: ${JSON.stringify(stub)}, shortCircuit: true } : next(name, at)`))
const { createMail, mailPlugin } = await import('./index.js')

test('报名字和版本', () => {
  assert.deepEqual(mailPlugin(), { name: 'mail', protocol: '0.1', blocks: [] })
})
test('队列的几个动作', async () => {
  const sent = [], mail = createMail({ api: { get: async path => path, post: async path => sent.push(path) } })
  assert.equal(await mail.load(), '/admin/mail')
  assert.equal(await mail.boxes(), '/admin/mail/boxes')
  await mail.test()
  await mail.again('a')
  await mail.drop('a')
  assert.deepEqual(sent, ['/admin/mail/test', '/admin/mail/a/again', '/admin/mail/a/drop'])
})

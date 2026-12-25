import assert from 'node:assert/strict'
import { test } from 'node:test'
import { createMail, mailPlugin } from './index.js'

test('报名字和版本', () => {
  assert.deepEqual(mailPlugin(), { name: 'mail', protocol: '0.1', requires: [], menus: [] })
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

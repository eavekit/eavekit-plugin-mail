import assert from 'node:assert/strict'
import { test } from 'node:test'
import { mailPlugin } from './index.js'

test('报名字和版本', () => {
  assert.deepEqual(mailPlugin(), { name: 'mail', protocol: '0.1', requires: [], menus: [] })
})

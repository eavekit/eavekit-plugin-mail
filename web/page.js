// 现成的邮件页，在后台安装时由插件管理加载。站点也可以不用它，照 index.js 自己写
import { h } from 'vue'
import { createMail, mailPlugin } from './index.js'
import { inZone, page, stamp, t } from './parts.js'
import { words } from './text.js'

export const createPage = host => {
  inZone(host)
  const mail = createMail(host)
  const load = async ({ s }) => { const [got, all] = await Promise.all([mail.load(), mail.boxes()]); Object.assign(s, { on: got.on, items: got.items, boxes: all.items, checked: all.checked }) }
  const then = (k, what, text) => async () => { await what(); await load(k); k.say(text) }
  return page('mail', () => t('page.title'), {
    state: { on: false, items: [], boxes: [], checked: '' }, load, fresh: true,
    view: k => [
      k.s.on ? h('p', t('on')) : h('p', { class: 'none' }, t('off')),
      h('div', { class: 'acts' }, k.main(t('test'), async () => { await mail.test(); k.say(t('tested')) }, { disabled: !k.s.on })),
      h('h3', t('queue')),
      k.s.items.length ? h('ul', k.s.items.map(x => k.row(x.id, x.subject, [
        x.count > 1 && t('merged', { n: x.count }), x.tries ? t('tried', { n: x.tries, at: stamp(x.after) }) : t('due', { at: stamp(x.after) }), x.error && h('small', { class: 'bad' }, x.error)
      ], [k.act(t('now'), then(k, () => mail.again(x.id), t('soon'))), k.sure(x.id, t('drop'), t('drop.why'), t('drop'), then(k, () => mail.drop(x.id), t('dropped')))]))) : k.none(t('none')),
      h('details', [h('summary', t('codes')), h('ul', k.s.boxes.map(b => k.row(b.name, b.name, [b.password, b.refused], h('a', { href: b.page, target: '_blank', rel: 'noopener noreferrer' }, t('guide'))))), h('small', t('checked', { day: k.s.checked }))])
    ]
  })
}

// title 给旧版框架看，新版用 label，跟着语言变
export default host => mailPlugin({ blocks: [{ id: 'all', path: '/mail', title: '邮件', label: () => words(host)('page.title'), // i18n: 旧版框架只认 title
  component: createPage(host), perm: 'mail:manage', fits: ['page'] }] })

// 现成的邮件页，在后台安装时由插件管理加载。站点也可以不用它，照 index.js 自己写
import { h } from 'vue'
import { definePlugin } from 'eavekit-web'
import { createMail, mailPlugin } from './index.js'
import { page, stamp } from './parts.js'

export const createPage = host => {
  const mail = createMail(host)
  const load = async ({ s }) => { const [got, all] = await Promise.all([mail.load(), mail.boxes()]); Object.assign(s, { on: got.on, items: got.items, boxes: all.items, checked: all.checked }) }
  const then = (k, what, text) => async () => { await what(); await load(k); k.say(text) }
  return page('mail', '邮件', {
    state: { on: false, items: [], boxes: [], checked: '' }, load, fresh: true,
    view: k => [
      k.s.on ? h('p', '发信开着') : h('p', { class: 'none' }, '还没设置好，信都不会发。先在设置里选用哪家的邮箱，填好账号和密码'),
      h('div', { class: 'acts' }, k.main('发一封测试信', async () => { await mail.test(); k.say('发出去了，看看站长的邮箱，垃圾箱也翻一下') }, { disabled: !k.s.on })),
      h('h3', '等着发的'),
      k.s.items.length ? h('ul', k.s.items.map(x => k.row(x.id, x.subject, [
        x.count > 1 && `攒了 ${x.count} 条`, x.tries ? `试过 ${x.tries} 次，${stamp(x.after)} 再试` : `${stamp(x.after)} 发`, x.error && h('small', { class: 'bad' }, x.error)
      ], [k.act('马上发', then(k, () => mail.again(x.id), '一分钟内就发')), k.sure(x.id, '不发了', '撤掉就找不回来了', '撤掉', then(k, () => mail.drop(x.id), '撤掉了'))]))) : k.none('没有，都发出去了'),
      h('details', [h('summary', '密码在哪里拿'), h('ul', k.s.boxes.map(b => k.row(b.name, b.name, [b.password, b.refused], h('a', { href: b.page, target: '_blank', rel: 'noopener noreferrer' }, '官方说明')))), h('small', `照各家官方说明写的，${k.s.checked} 查过`)])
    ]
  })
}

export default host => definePlugin(mailPlugin({ menus: [{ path: '/mail', title: '邮件', component: createPage(host) }] }))

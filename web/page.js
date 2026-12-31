// 现成的邮件页，在后台安装时由插件管理加载。站点也可以不用它，照 index.js 自己写
import { h } from 'vue'
import { createMail, mailPlugin } from './index.js'
import { inZone, page, stamp } from './parts.js'

export const createPage = host => {
  inZone(host)
  const mail = createMail(host)
  const load = async ({ s }) => { const [got, all] = await Promise.all([mail.load(), mail.boxes()]); Object.assign(s, { on: got.on, items: got.items, boxes: all.items, checked: all.checked }) }
  const then = (k, what, text) => async () => { await what(); await load(k); k.say(text) }
  return page('mail', '邮件', {
    state: { on: false, items: [], boxes: [], checked: '' }, load, fresh: true,
    view: k => [
      k.s.on ? h('p', '邮件发送已启用') : h('p', { class: 'none' }, '邮件未配置，暂不发送。请先在设置中选择邮箱服务商，并填写账号和密码'),
      h('div', { class: 'acts' }, k.main('发送测试邮件', async () => { await mail.test(); k.say('测试邮件已发送，请检查站长邮箱（包括垃圾邮件）') }, { disabled: !k.s.on })),
      h('h3', '待发送'),
      k.s.items.length ? h('ul', k.s.items.map(x => k.row(x.id, x.subject, [
        x.count > 1 && `合并 ${x.count} 条`, x.tries ? `已尝试 ${x.tries} 次，将于 ${stamp(x.after)} 重试` : `将于 ${stamp(x.after)} 发送`, x.error && h('small', { class: 'bad' }, x.error)
      ], [k.act('立即发送', then(k, () => mail.again(x.id), '将在 1 分钟内发送')), k.sure(x.id, '删除', '删除后无法恢复', '删除', then(k, () => mail.drop(x.id), '已删除邮件'))]))) : k.none('暂无待发送的邮件'),
      h('details', [h('summary', '如何获取授权码'), h('ul', k.s.boxes.map(b => k.row(b.name, b.name, [b.password, b.refused], h('a', { href: b.page, target: '_blank', rel: 'noopener noreferrer' }, '官方说明')))), h('small', `根据各服务商官方说明整理，更新于 ${k.s.checked}`)])
    ]
  })
}

export default host => mailPlugin({ blocks: [{ id: 'all', path: '/mail', title: '邮件', component: createPage(host), perm: 'mail:manage', fits: ['page'] }] })

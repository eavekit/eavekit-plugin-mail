// 邮件的前端：只有逻辑，页面由站点写。界面上的几块由站点传进来
import { definePlugin } from 'eavekit-web'

export const mailPlugin = ({ blocks = [] } = {}) => definePlugin({ name: 'mail', protocol: '0.1', blocks })

// host.api 见协议第 10 节。每一封是 { id, subject, count, tries, after, error }，after 是什么时候再发，毫秒
export const createMail = ({ api }) => ({
  load: () => api.get('/admin/mail'),
  boxes: () => api.get('/admin/mail/boxes'), // { checked, items: [{ name, host, port, password, page, refused }] }，password 是密码在哪里拿
  test: () => api.post('/admin/mail/test'),
  again: id => api.post(`/admin/mail/${id}/again`),
  drop: id => api.post(`/admin/mail/${id}/drop`)
})

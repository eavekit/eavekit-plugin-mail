// 邮件没有页面，只报个名字，站点的清单里前后端对得上
export const mailPlugin = ({ menus = [] } = {}) => ({ name: 'mail', protocol: '0.1', requires: [], menus })

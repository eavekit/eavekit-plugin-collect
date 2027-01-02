// 收集的前端：只有逻辑，页面由站点写。界面上的几块由站点传进来
import { definePlugin } from 'eavekit-web'
import { words } from './text.js'

export const collectPlugin = ({ blocks = [], slots = {} } = {}) => definePlugin({ name: 'collect', protocol: '0.1', blocks, slots })

export const size = n => n < 1024 ? `${n} B` : n < 1 << 20 ? `${Math.round(n / 1024)} KB` : `${(n < 1 << 30 ? n / (1 << 20) : n / (1 << 30)).toFixed(1).replace('.0', '')} ${n < 1 << 30 ? 'MB' : 'GB'}`

/** 有哪些软件：定过收集的，和只发过密钥、停过版本的 */
export const appsOf = box => [...new Set([...box.forms, ...box.keys, ...box.stops].map(x => x.app))]

const plain = x => typeof x === 'object' && x !== null && !Array.isArray(x)
/** 一个字段的值写成给人看的一行，t 是 text.js 的 words(host)，不给就是中文。收的时候是别的种类，后来改过的，照原样写 */
export const told = (part, value, t = words({})) => {
  if (value === null || value === undefined) return t('none')
  const fits = part.kind === 'rows' ? Array.isArray(value) && value.every(plain) : plain(value) === ['build', 'group'].includes(part.kind) && !Array.isArray(value)
  if (!fits) return JSON.stringify(value)
  if (part.kind === 'choice') return part.said?.[value] || value
  if (part.kind === 'build') return t('build', { version: value.version, platform: value.platform })
  if (part.kind === 'group') return part.fields.map(p => `${p.name} ${told(p, value[p.key], t)}`).join(t('sep'))
  if (part.kind === 'rows') return value.map(row => part.fields.map(p => told(p, row[p.key], t)).join(' ')).join(t('semi')) || t('none')
  return String(value)
}

// 用 Vue 的站点把 reactive 传进来，s 变了页面就跟着变。host.api 见协议第 10 节
export const createCollect = (host, { reactive = x => x } = {}) => {
  const { api } = host, t = words(host), s = reactive({ box: null, rows: [], more: false, item: null })
  const post = async (path, body) => { s.box = await api.post('/collect' + path, body) }
  const load = async () => { s.box = await api.get('/collect') }
  let turn = 0
  /** 一种收集里收来的。keep 是前面的留着，接着往后取 */
  const list = async (id, keep = false) => {
    const mine = ++turn, had = keep ? s.rows : [], got = await api.get(`/collect/forms/${id}/items`, { after: had.length })
    if (mine === turn) Object.assign(s, { rows: [...had, ...got.rows.filter(r => !had.some(x => x.id === r.id))], more: got.more })
  }
  const settle = async (row, path, body) => { await api.post(`/collect/items/${row.id}/${path}`, body); s.item = null; await Promise.all([load(), list(row.form)]) }
  return {
    s, load, list,
    form: id => s.box.forms.find(f => f.id === id),
    link: f => s.box.url ? `${s.box.url}/${f.app}/${f.name}` : '',
    look: async id => { s.item = await api.get(`/collect/items/${id}`) },
    /** 做好了，内容马上删。note 是做在哪一版，交的人看得到 */
    done: (row, note) => settle(row, 'done', { note }),
    drop: row => settle(row, 'remove'),
    /** 能拿去改的写法，存的时候原样交回来 */
    text: f => JSON.stringify(Object.fromEntries(['app', 'name', 'title', 'label', 'fields', 'limits'].map(k => [k, f[k]])), null, 2),
    save: text => {
      let form
      try { form = JSON.parse(text) } catch { throw new Error(t('json')) }
      return post('/forms', form).then(() => form.app)
    },
    open: (f, open) => post(`/forms/${f.id}/switch`, { open }),
    remove: f => post(`/forms/${f.id}/remove`),
    give: async app => (await api.post('/collect/keys', { app })).key,
    takeBack: id => post(`/keys/${id}/remove`),
    stop: (app, build, off) => post('/stops', { app, build, off })
  }
}

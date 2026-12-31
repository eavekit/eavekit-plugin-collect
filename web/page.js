// 现成的收集页，在后台安装时由插件管理加载。站点也可以不用它，照 index.js 自己写
import { h, reactive, watch } from 'vue'
import { appsOf, collectPlugin, createCollect, size, told } from './index.js'
import { ago, inZone, page, stamp } from './parts.js'

const START = `{
  "app": "my-app",
  "name": "feedback",
  "title": "用户反馈",
  "label": "kind",
  "fields": [
    { "key": "kind", "name": "类型", "kind": "choice", "choices": ["无法使用", "功能建议"], "same": true },
    { "key": "text", "name": "内容", "kind": "text", "most": 200, "same": true }
  ]
}`
const LONG = 200 // 长的单独放一块

/** app 写了就只管这一个软件，放在别的页面里用。seen 每次数据换了都叫一声 */
export const createPage = (host, app = '', seen = () => {}) => {
  inZone(host)
  const c = createCollect(host, { reactive }), { s } = c, can = () => host.can('collect:manage')
  watch(() => s.box, box => seen(box))
  const go = (k, what) => k.run(async () => { await what(); k.s.note = '' })
  const back = (k, text, what) => h('div', { class: 'acts' }, [k.button(text, what)])

  const save = (row, one) => {
    const url = URL.createObjectURL(new Blob([JSON.stringify(one.data, null, 2)], { type: 'application/json' }))
    Object.assign(document.createElement('a'), { href: url, download: `${row.label.replace(/[^\p{L}\p{N}]+/gu, '-')}-${one.id}.json` }).click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }

  // 收来的是别人写的，只当文字放，不当网页画
  const content = (k, f, row, one, n) => {
    const known = f.fields.map(p => [p.key, p.name, one.data[p.key] === undefined ? '无' : told(p, one.data[p.key])])
    const lost = Object.keys(one.data).filter(key => !f.fields.some(p => p.key === key)).map(key => [key, key, JSON.stringify(one.data[key])]) // 收的时候有，后来改掉的字段
    const all = [...known, ...lost], long = ([, , text]) => text.length > LONG
    return h('section', { key: one.id }, [
      row.bodies.length > 1 && h('h3', `第 ${n + 1} 份`),
      h('dl', [...all.filter(x => !long(x)).flatMap(([, name, text]) => [h('dt', name), h('dd', text)]), h('dt', '提交时间'), h('dd', `${stamp(one.at)}，${size(one.size)}`)]),
      all.filter(long).map(([key, name, text]) => [h('h4', { key }, name), h('pre', { tabindex: 0 }, text)]),
      h('div', { class: 'acts' }, [k.button('下载', () => save(row, one), { 'aria-label': `下载第 ${n + 1} 份` })])
    ])
  }

  const single = (k, f) => {
    const row = s.item
    return [
      back(k, `返回${f.title}`, () => { s.item = null }),
      h('h3', row.label),
      h('p', [`${row.people} 人提交`, h('small', row.sure ? '来源已验证' : '来源未验证，可能不是由软件提交')]),
      row.done ? h('p', `已完成${row.note ? `：${row.note}` : ''}，内容已删除`) : row.bodies.map((one, n) => content(k, f, row, one, n)),
      can() && h('div', { class: 'box' }, [
        !row.done && k.field('完成版本（提交者可见）', { value: k.s.note, maxlength: 80, placeholder: '0.4.0', onInput: e => { k.s.note = e.target.value } }),
        h('div', { class: 'acts' }, [
          !row.done && k.sure('done', '标为完成', '内容将立即删除，无法恢复', '标为完成', async () => { await c.done(row, k.s.note.trim()); k.s.note = ''; k.say(`${row.label}已完成，内容已删除`) }, { class: 'main' }),
          k.sure('drop', '删除', '将删除整条内容，无法恢复', '删除', async () => { await c.drop(row); k.say('已删除') })
        ])
      ])
    ]
  }

  const list = (k, f) => [
    back(k, '返回收集列表', () => { k.s.form = 0 }),
    h('h3', f.title),
    s.rows.length ? h('ul', s.rows.map(r => h('li', { key: r.id }, [h('div', { class: 'what' }, [k.button([
      h('b', r.label), h('small', [r.done ? `已完成${r.note ? `，${r.note}` : ''}` : '待处理', `${r.people} 人`, ago(r.at), !r.sure && '来源未验证'].filter(Boolean).join('，'))
    ], () => go(k, () => c.look(r.id)), { class: 'open' })])]))) : k.none('暂无内容'),
    s.more && h('div', { class: 'acts' }, [k.act('加载更多', () => c.list(f.id, true))])
  ]

  const limits = f => {
    const x = f.limits
    return h('dl', [
      ['收集字段', f.fields.map(p => p.name).join('、')],
      ['每日上限', `每个网络 ${x.each} 份，合计 ${x.total} 份。来源未验证的单独计算：${x.loose_each} 份和 ${x.loose_total} 份`],
      ['单份大小', `最大 ${size(x.bytes)}；相同内容合并为一条，不同内容最多保留 ${x.samples} 份`],
      ['保留时间', `完成后立即删除，最长 ${x.days} 天`],
      ['积压上限', `${x.waiting} 条待处理`],
      ['地址', c.link(f) || '未填写“公开地址”']
    ].flatMap(([a, b]) => [h('dt', a), h('dd', b)]))
  }

  const row = (k, f) => h('li', { key: f.id }, [
    h('div', { class: 'what' }, [k.button([h('b', f.title), h('small', [f.fresh ? `${f.fresh} 条待处理` : '暂无待处理内容', f.done > 0 && `${f.done} 条已完成`, !f.open && '已停用'].filter(Boolean).join('，'))],
      () => k.run(async () => { await c.list(f.id); k.s.form = f.id }), { class: 'open' }), f.open && f.full && h('small', { class: 'bad' }, `已停止接收：${f.full}`)]),
    can() && h('div', { class: 'acts' }, [f.open ? k.sure(`off${f.id}`, '停用', '停用后不再接收新内容，已收集的内容保留', '停用', () => c.open(f, false)) : k.main('启用', () => c.open(f, true))]),
    h('details', [h('summary', '字段与限制'), limits(f), can() && h('div', { class: 'acts' }, [
      k.button('编辑', () => { Object.assign(k.s, { draft: c.text(f), old: f.title }) }),
      k.sure(`gone${f.id}`, '删除', `将删除“${f.title}”及其全部内容，无法恢复`, '删除', async () => { await c.remove(f); k.say('已删除') })
    ])])
  ])

  const editor = k => h('form', { class: 'box', onSubmit: e => { e.preventDefault(); k.run(async () => { const to = await c.save(k.s.draft); k.s.draft = ''; k.say(app && to !== app ? `已保存到 ${to} 页面` : k.s.old ? '已保存' : '已添加，尚未启用') }) } }, [
    h('h3', k.s.old ? `编辑“${k.s.old}”` : '添加收集项'),
    k.field('格式见说明中的“收集项定义”', { class: 'long', value: k.s.draft, required: true, spellcheck: false, onInput: e => { k.s.draft = e.target.value } }, 'textarea'),
    h('div', { class: 'acts' }, [h('button', { class: 'main', disabled: k.s.busy }, k.s.old ? '保存' : '保存'), k.button('取消', () => { k.s.draft = '' })])
  ])

  const keys = (k, name) => {
    const mine = s.box.keys.filter(x => x.app === name), off = s.box.stops.filter(x => x.app === name)
    return h('details', [h('summary', `来源验证：${mine.length ? `${mine.length} 个总密钥` : '暂无总密钥'}`),
      h('p', h('small', '打包时使用总密钥为每个版本生成独立密钥。没有密钥也能接收，但每日上限较低，并标记为“来源未验证”')),
      k.s.key?.app === name && h('div', { class: 'box' }, [h('p', '仅显示一次，请保存到项目仓库的 Secrets'), h('code', k.s.key.text), h('div', { class: 'acts' }, [
        navigator.clipboard && k.act('复制', async () => { await navigator.clipboard.writeText(k.s.key.text); k.say('已复制') }), k.button('关闭', () => { k.s.key = null })])]),
      h('ul', [
        ...mine.map(x => k.row(`k${x.id}`, `创建于 ${stamp(x.at)}`, '', [k.sure(`key${x.id}`, '吊销', '吊销后，用它打包的版本将视为来源未验证', '吊销', async () => { await c.takeBack(x.id); k.say('已吊销密钥') })])),
        ...off.map(x => k.row(x.build, x.build, '此版本已停用，不接收提交', [k.act('启用', () => c.stop(name, x.build, false), { 'aria-label': `启用 ${x.build}` })]))]),
      h('div', { class: 'acts' }, [
        mine.length < 2 && k.act(mine.length ? '创建备用总密钥' : '创建总密钥', async () => { const text = await c.give(name); k.s.key = { app: name, text }; await c.load() }),
        k.s.stop !== name && k.button('停用版本', () => { Object.assign(k.s, { stop: name, build: '' }) })]),
      k.s.stop === name && h('form', { class: 'box', onSubmit: e => { e.preventDefault(); k.run(async () => { await c.stop(name, k.s.build.trim(), true); k.s.stop = ''; k.say('版本已停用') }) } }, [
        k.field('版本/平台', { value: k.s.build, required: true, placeholder: '0.17.0/windows', onInput: e => { k.s.build = e.target.value } }),
        h('div', { class: 'acts' }, [h('button', { class: 'main', disabled: k.s.busy }, '停用'), k.button('取消', () => { k.s.stop = '' })])])
    ])
  }

  return page('collect', app ? '' : '收集', { // 放在别的页面里时，那边已经有标题了
    state: { form: 0, note: '', draft: '', old: '', key: null, stop: '', build: '' }, load: () => c.load(), fresh: true,
    view: k => {
      const forms = s.box.forms.filter(f => !app || f.app === app), now = forms.find(f => f.id === k.s.form)
      if (now) return s.item ? single(k, now) : list(k, now)
      const apps = appsOf(s.box).filter(x => !app || x === app)
      return [
        !app && h('p', `已用 ${size(s.box.used)}，上限 ${size(s.box.space)}`),
        can() && !k.s.draft && h('div', { class: 'acts' }, [k.button('添加收集项', () => { Object.assign(k.s, { draft: START.replace('my-app', app || 'my-app'), old: '' }) }, { class: 'main' })]),
        k.s.draft && editor(k),
        apps.length ? apps.map(name => h('section', { key: name }, [!app && h('h3', name), h('ul', forms.filter(f => f.app === name).map(f => row(k, f))), can() && keys(k, name)])) : !k.s.draft && k.none('暂无收集项')
      ]
    }
  })
}

/** 给软件管理页用的一栏：component 是固定的，软件名用属性 app 传；apps() 是收集里有哪些软件，badge(app) 是几条未处理；can() 是假的就不要放 */
export const createPart = host => {
  const known = reactive({ apps: [], fresh: {} }), made = new Map(), can = () => host.can('collect:read')
  const seen = box => {
    const fresh = {}
    for (const f of box.forms) fresh[f.app] = (fresh[f.app] || 0) + f.fresh
    Object.assign(known, { apps: appsOf(box), fresh })
  }
  let asked = false
  const ask = () => { if (!asked && can()) { asked = true; host.api.get('/collect').then(seen, () => { asked = false }) } }
  return {
    title: '收集', can,
    apps: () => { ask(); return known.apps },
    badge: app => { ask(); return known.fresh[app] || 0 },
    component: { name: 'EavekitCollectPart', props: { app: { type: String, required: true } }, setup: props => () => {
      if (!made.has(props.app)) made.set(props.app, createPage(host, props.app, seen))
      return h(made.get(props.app), { key: props.app })
    } }
  }
}

export default host => collectPlugin({
  blocks: [{ id: 'all', path: '/collect', title: '收集', component: createPage(host), fits: ['page'], perm: 'collect:read' }],
  slots: { 'downloads.app': createPart(host) }
})

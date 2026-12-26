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
    { "key": "kind", "name": "哪一类", "kind": "choice", "choices": ["用不了", "想要"], "same": true },
    { "key": "text", "name": "说了什么", "kind": "text", "most": 200, "same": true }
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
    const known = f.fields.map(p => [p.key, p.name, one.data[p.key] === undefined ? '没有' : told(p, one.data[p.key])])
    const lost = Object.keys(one.data).filter(key => !f.fields.some(p => p.key === key)).map(key => [key, key, JSON.stringify(one.data[key])]) // 收的时候有，后来改掉的字段
    const all = [...known, ...lost], long = ([, , text]) => text.length > LONG
    return h('section', { key: one.id }, [
      row.bodies.length > 1 && h('h3', `第 ${n + 1} 份`),
      h('dl', [...all.filter(x => !long(x)).flatMap(([, name, text]) => [h('dt', name), h('dd', text)]), h('dt', '交来'), h('dd', `${stamp(one.at)}，${size(one.size)}`)]),
      all.filter(long).map(([key, name, text]) => [h('h4', { key }, name), h('pre', { tabindex: 0 }, text)]),
      h('div', { class: 'acts' }, [k.button('下载这一份', () => save(row, one), { 'aria-label': `下载第 ${n + 1} 份` })])
    ])
  }

  const single = (k, f) => {
    const row = s.item
    return [
      back(k, `回到${f.title}`, () => { s.item = null }),
      h('h3', row.label),
      h('p', [`${row.people} 人交过`, h('small', row.sure ? '来源核对过' : '来源没核对，可能不是软件交来的')]),
      row.done ? h('p', `做好了${row.note ? `：${row.note}` : ''}，内容已经删了`) : row.bodies.map((one, n) => content(k, f, row, one, n)),
      can() && h('div', { class: 'box' }, [
        !row.done && k.field('做在哪一版，交的人看得到', { value: k.s.note, maxlength: 80, placeholder: '0.4.0', onInput: e => { k.s.note = e.target.value } }),
        h('div', { class: 'acts' }, [
          !row.done && k.sure('done', '做好了', '内容马上删，找不回来', '做好了', async () => { await c.done(row, k.s.note.trim()); k.s.note = ''; k.say(`${row.label}做好了，内容删掉了`) }, { class: 'main' }),
          k.sure('drop', '删掉', '整条删掉，找不回来', '删掉', async () => { await c.drop(row); k.say('删掉了') })
        ])
      ])
    ]
  }

  const list = (k, f) => [
    back(k, '回到全部', () => { k.s.form = 0 }),
    h('h3', f.title),
    s.rows.length ? h('ul', s.rows.map(r => h('li', { key: r.id }, [h('div', { class: 'what' }, [k.button([
      h('b', r.label), h('small', [r.done ? `做好了${r.note ? `，${r.note}` : ''}` : '还没处理', `${r.people} 人`, ago(r.at), !r.sure && '来源没核对'].filter(Boolean).join('，'))
    ], () => go(k, () => c.look(r.id)), { class: 'open' })])]))) : k.none('还没有人交过'),
    s.more && h('div', { class: 'acts' }, [k.act('再看一些', () => c.list(f.id, true))])
  ]

  const limits = f => {
    const x = f.limits
    return h('dl', [
      ['收什么', f.fields.map(p => p.name).join('、')],
      ['一天几份', `一个网络 ${x.each} 份，一共 ${x.total} 份。来源没核对的另外算，${x.loose_each} 份和 ${x.loose_total} 份`],
      ['一份多大', `最大 ${size(x.bytes)}，一样的合成一条，不一样的最多留 ${x.samples} 份`],
      ['留多久', `做好了就删，最长 ${x.days} 天`],
      ['攒到多少停', `${x.waiting} 条没处理`],
      ['地址', c.link(f) || '还没填“对外的网址”']
    ].flatMap(([a, b]) => [h('dt', a), h('dd', b)]))
  }

  const row = (k, f) => h('li', { key: f.id }, [
    h('div', { class: 'what' }, [k.button([h('b', f.title), h('small', [f.fresh ? `${f.fresh} 条没处理` : '没有要处理的', f.done > 0 && `${f.done} 条做好了`, !f.open && '关着'].filter(Boolean).join('，'))],
      () => k.run(async () => { await c.list(f.id); k.s.form = f.id }), { class: 'open' }), f.open && f.full && h('small', { class: 'bad' }, `停收了：${f.full}`)]),
    can() && h('div', { class: 'acts' }, [f.open ? k.sure(`off${f.id}`, '关掉', '关了就不收新的，收来的还在', '关掉', () => c.open(f, false)) : k.main('打开', () => c.open(f, true))]),
    h('details', [h('summary', '收什么、留多久'), limits(f), can() && h('div', { class: 'acts' }, [
      k.button('改', () => { Object.assign(k.s, { draft: c.text(f), old: f.title }) }),
      k.sure(`gone${f.id}`, '删掉', `删掉“${f.title}”和收来的全部内容，找不回来`, '删掉', async () => { await c.remove(f); k.say('删掉了') })
    ])])
  ])

  const editor = k => h('form', { class: 'box', onSubmit: e => { e.preventDefault(); k.run(async () => { const to = await c.save(k.s.draft); k.s.draft = ''; k.say(app && to !== app ? `存到 ${to} 那一页了` : k.s.old ? '存好了' : '加上了，还关着') }) } }, [
    h('h3', k.s.old ? `改“${k.s.old}”` : '加一种收集'),
    k.field('写法见说明里的“定收什么”', { class: 'long', value: k.s.draft, required: true, spellcheck: false, onInput: e => { k.s.draft = e.target.value } }, 'textarea'),
    h('div', { class: 'acts' }, [h('button', { class: 'main', disabled: k.s.busy }, k.s.old ? '存' : '加上'), k.button('取消', () => { k.s.draft = '' })])
  ])

  const keys = (k, name) => {
    const mine = s.box.keys.filter(x => x.app === name), off = s.box.stops.filter(x => x.app === name)
    return h('details', [h('summary', `验来源：${mine.length ? `${mine.length} 把总密钥` : '还没有总密钥'}`),
      h('p', h('small', '打包时用总密钥给每一版算一把自己的。没有也能收，只是名额少，标着“来源没核对”')),
      k.s.key?.app === name && h('div', { class: 'box' }, [h('p', '只显示这一次，存进项目仓库的 Secrets'), h('code', k.s.key.text), h('div', { class: 'acts' }, [
        navigator.clipboard && k.act('复制', async () => { await navigator.clipboard.writeText(k.s.key.text); k.say('复制好了') }), k.button('收起', () => { k.s.key = null })])]),
      h('ul', [
        ...mine.map(x => k.row(`k${x.id}`, `${stamp(x.at)} 发的`, '', [k.sure(`key${x.id}`, '作废', '用它打的包以后都算来源没核对', '作废', async () => { await c.takeBack(x.id); k.say('作废了') })])),
        ...off.map(x => k.row(x.build, x.build, '这一版停了，交来的不收', [k.act('放回来', () => c.stop(name, x.build, false), { 'aria-label': `放回 ${x.build}` })]))]),
      h('div', { class: 'acts' }, [
        mine.length < 2 && k.act(mine.length ? '再发一把，换的时候用' : '发一把', async () => { const text = await c.give(name); k.s.key = { app: name, text }; await c.load() }),
        k.s.stop !== name && k.button('停掉一版', () => { Object.assign(k.s, { stop: name, build: '' }) })]),
      k.s.stop === name && h('form', { class: 'box', onSubmit: e => { e.preventDefault(); k.run(async () => { await c.stop(name, k.s.build.trim(), true); k.s.stop = ''; k.say('停掉了') }) } }, [
        k.field('版本/平台', { value: k.s.build, required: true, placeholder: '0.17.0/windows', onInput: e => { k.s.build = e.target.value } }),
        h('div', { class: 'acts' }, [h('button', { class: 'main', disabled: k.s.busy }, '停掉'), k.button('取消', () => { k.s.stop = '' })])])
    ])
  }

  return page('collect', app ? '' : '收集', { // 放在别的页面里时，那边已经有标题了
    state: { form: 0, note: '', draft: '', old: '', key: null, stop: '', build: '' }, load: () => c.load(), fresh: true,
    view: k => {
      const forms = s.box.forms.filter(f => !app || f.app === app), now = forms.find(f => f.id === k.s.form)
      if (now) return s.item ? single(k, now) : list(k, now)
      const apps = appsOf(s.box).filter(x => !app || x === app)
      return [
        !app && h('p', `占了 ${size(s.box.used)}，最多 ${size(s.box.space)}`),
        can() && !k.s.draft && h('div', { class: 'acts' }, [k.button('加一种收集', () => { Object.assign(k.s, { draft: START.replace('my-app', app || 'my-app'), old: '' }) })]),
        k.s.draft && editor(k),
        apps.length ? apps.map(name => h('section', { key: name }, [!app && h('h3', name), h('ul', forms.filter(f => f.app === name).map(f => row(k, f))), can() && keys(k, name)])) : !k.s.draft && k.none('还没有收集')
      ]
    }
  })
}

/** 给软件管理页用的一栏：component 是固定的，软件名用属性 app 传；apps() 是收集里有哪些软件，badge(app) 是几条没处理；can() 是假的就不要放 */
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

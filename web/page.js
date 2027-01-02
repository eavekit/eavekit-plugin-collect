// 现成的收集页，在后台安装时由插件管理加载。站点也可以不用它，照 index.js 自己写
import { h, reactive, watch } from 'vue'
import { appsOf, collectPlugin, createCollect, size, told } from './index.js'
import { ago, inZone, page, stamp, t } from './parts.js'
import { words } from './text.js'

const start = () => `{
  "app": "my-app",
  "name": "feedback",
  "title": "${t('start.title')}",
  "label": "kind",
  "fields": [
    { "key": "kind", "name": "${t('start.kind')}", "kind": "choice", "choices": ["${t('start.broken')}", "${t('start.idea')}"], "same": true },
    { "key": "text", "name": "${t('start.text')}", "kind": "text", "most": 200, "same": true }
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
    const known = f.fields.map(p => [p.key, p.name, one.data[p.key] === undefined ? t('none') : told(p, one.data[p.key], t)])
    const lost = Object.keys(one.data).filter(key => !f.fields.some(p => p.key === key)).map(key => [key, key, JSON.stringify(one.data[key])]) // 收的时候有，后来改掉的字段
    const all = [...known, ...lost], long = ([, , text]) => text.length > LONG
    return h('section', { key: one.id }, [
      row.bodies.length > 1 && h('h3', t('copy', { n: n + 1 })),
      h('dl', [...all.filter(x => !long(x)).flatMap(([, name, text]) => [h('dt', name), h('dd', text)]), h('dt', t('at')), h('dd', t('at.size', { at: stamp(one.at), size: size(one.size) }))]),
      all.filter(long).map(([key, name, text]) => [h('h4', { key }, name), h('pre', { tabindex: 0 }, text)]),
      h('div', { class: 'acts' }, [k.button(t('download'), () => save(row, one), { 'aria-label': t('download.n', { n: n + 1 }) })])
    ])
  }

  const single = (k, f) => {
    const row = s.item
    return [
      back(k, t('back.to', { title: f.title }), () => { s.item = null }),
      h('h3', row.label),
      h('p', [t('people', { n: row.people }), h('small', row.sure ? t('sure') : t('unsure'))]),
      row.done ? h('p', t('finished', { noted: row.note ? 'yes' : 'no', note: row.note })) : row.bodies.map((one, n) => content(k, f, row, one, n)),
      can() && h('div', { class: 'box' }, [
        !row.done && k.field(t('note'), { value: k.s.note, maxlength: 80, placeholder: '0.4.0', onInput: e => { k.s.note = e.target.value } }),
        h('div', { class: 'acts' }, [
          !row.done && k.sure('done', t('done'), t('done.why'), t('done'), async () => { await c.done(row, k.s.note.trim()); k.s.note = ''; k.say(t('done.said', { label: row.label })) }, { class: 'main' }),
          k.sure('drop', t('delete'), t('delete.why'), t('delete'), async () => { await c.drop(row); k.say(t('deleted')) })
        ])
      ])
    ]
  }

  const list = (k, f) => [
    back(k, t('back'), () => { k.s.form = 0 }),
    h('h3', f.title),
    s.rows.length ? h('ul', s.rows.map(r => h('li', { key: r.id }, [h('div', { class: 'what' }, [k.button([
      h('b', r.label), h('small', [r.done ? t('row.done', { noted: r.note ? 'yes' : 'no', note: r.note }) : t('row.waiting'), t('row.people', { n: r.people }), ago(r.at), !r.sure && t('row.unsure')].filter(Boolean).join(t('sep')))
    ], () => go(k, () => c.look(r.id)), { class: 'open' })])]))) : k.none(t('empty')),
    s.more && h('div', { class: 'acts' }, [k.act(t('more'), () => c.list(f.id, true))])
  ]

  const limits = f => {
    const x = f.limits
    return h('dl', [
      [t('lim.fields'), f.fields.map(p => p.name).join(t('list'))],
      [t('lim.day'), t('lim.day.text', { each: x.each, total: x.total, loose: x.loose_each, all: x.loose_total })],
      [t('lim.size'), t('lim.size.text', { size: size(x.bytes), n: x.samples })],
      [t('lim.keep'), t('lim.keep.text', { n: x.days })],
      [t('lim.waiting'), t('lim.waiting.text', { n: x.waiting })],
      [t('lim.link'), c.link(f) || t('lim.link.none')]
    ].flatMap(([a, b]) => [h('dt', a), h('dd', b)]))
  }

  const row = (k, f) => h('li', { key: f.id }, [
    h('div', { class: 'what' }, [k.button([h('b', f.title), h('small', [t('fresh', { n: f.fresh }), f.done > 0 && t('count', { n: f.done }), !f.open && t('off')].filter(Boolean).join(t('sep')))],
      () => k.run(async () => { await c.list(f.id); k.s.form = f.id }), { class: 'open' }), f.open && f.full && h('small', { class: 'bad' }, t('full', { why: f.full }))]),
    can() && h('div', { class: 'acts' }, [f.open ? k.sure(`off${f.id}`, t('disable'), t('disable.why'), t('disable'), () => c.open(f, false)) : k.main(t('enable'), () => c.open(f, true))]),
    h('details', [h('summary', t('details')), limits(f), can() && h('div', { class: 'acts' }, [
      k.button(t('edit'), () => { Object.assign(k.s, { draft: c.text(f), old: f.title }) }),
      k.sure(`gone${f.id}`, t('delete'), t('remove.why', { title: f.title }), t('delete'), async () => { await c.remove(f); k.say(t('deleted')) })
    ])])
  ])

  const editor = k => h('form', { class: 'box', onSubmit: e => { e.preventDefault(); k.run(async () => { const to = await c.save(k.s.draft); k.s.draft = ''; k.say(app && to !== app ? t('saved.to', { app: to }) : k.s.old ? t('saved') : t('added')) }) } }, [
    h('h3', k.s.old ? t('editing', { title: k.s.old }) : t('add')),
    k.field(t('format'), { class: 'long', value: k.s.draft, required: true, spellcheck: false, onInput: e => { k.s.draft = e.target.value } }, 'textarea'),
    h('div', { class: 'acts' }, [h('button', { class: 'main', disabled: k.s.busy }, t('save')), k.button(t('cancel'), () => { k.s.draft = '' })])
  ])

  const keys = (k, name) => {
    const mine = s.box.keys.filter(x => x.app === name), off = s.box.stops.filter(x => x.app === name)
    return h('details', [h('summary', t('keys', { n: mine.length })),
      h('p', h('small', t('keys.why'))),
      k.s.key?.app === name && h('div', { class: 'box' }, [h('p', t('key.once')), h('code', k.s.key.text), h('div', { class: 'acts' }, [
        navigator.clipboard && k.act(t('key.copy'), async () => { await navigator.clipboard.writeText(k.s.key.text); k.say(t('copied')) }), k.button(t('close'), () => { k.s.key = null })])]),
      h('ul', [
        ...mine.map(x => k.row(`k${x.id}`, t('key.at', { at: stamp(x.at) }), '', [k.sure(`key${x.id}`, t('revoke'), t('revoke.why'), t('revoke'), async () => { await c.takeBack(x.id); k.say(t('revoked')) })])),
        ...off.map(x => k.row(x.build, x.build, t('stopped'), [k.act(t('enable'), () => c.stop(name, x.build, false), { 'aria-label': t('enable.build', { build: x.build }) })]))]),
      h('div', { class: 'acts' }, [
        mine.length < 2 && k.act(mine.length ? t('key.spare') : t('key.new'), async () => { const text = await c.give(name); k.s.key = { app: name, text }; await c.load() }),
        k.s.stop !== name && k.button(t('stop'), () => { Object.assign(k.s, { stop: name, build: '' }) })]),
      k.s.stop === name && h('form', { class: 'box', onSubmit: e => { e.preventDefault(); k.run(async () => { await c.stop(name, k.s.build.trim(), true); k.s.stop = ''; k.say(t('stop.said')) }) } }, [
        k.field(t('stop.build'), { value: k.s.build, required: true, placeholder: '0.17.0/windows', onInput: e => { k.s.build = e.target.value } }),
        h('div', { class: 'acts' }, [h('button', { class: 'main', disabled: k.s.busy }, t('disable')), k.button(t('cancel'), () => { k.s.stop = '' })])])
    ])
  }

  return page('collect', () => app ? '' : t('page.title'), { // 放在别的页面里时，那边已经有标题了
    state: { form: 0, note: '', draft: '', old: '', key: null, stop: '', build: '' }, load: () => c.load(), fresh: true,
    view: k => {
      const forms = s.box.forms.filter(f => !app || f.app === app), now = forms.find(f => f.id === k.s.form)
      if (now) return s.item ? single(k, now) : list(k, now)
      const apps = appsOf(s.box).filter(x => !app || x === app)
      return [
        !app && h('p', t('used', { used: size(s.box.used), space: size(s.box.space) })),
        can() && !k.s.draft && h('div', { class: 'acts' }, [k.button(t('add'), () => { Object.assign(k.s, { draft: start().replace('my-app', app || 'my-app'), old: '' }) }, { class: 'main' })]),
        k.s.draft && editor(k),
        apps.length ? apps.map(name => h('section', { key: name }, [!app && h('h3', name), h('ul', forms.filter(f => f.app === name).map(f => row(k, f))), can() && keys(k, name)])) : !k.s.draft && k.none(t('nothing'))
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
    title: '收集', label: () => words(host)('page.title'), can, // i18n: 旧版框架只认 title
    apps: () => { ask(); return known.apps },
    badge: app => { ask(); return known.fresh[app] || 0 },
    component: { name: 'EavekitCollectPart', props: { app: { type: String, required: true } }, setup: props => () => {
      if (!made.has(props.app)) made.set(props.app, createPage(host, props.app, seen))
      return h(made.get(props.app), { key: props.app })
    } }
  }
}

export default host => collectPlugin({
  blocks: [{ id: 'all', path: '/collect', title: '收集', label: () => words(host)('page.title'), component: createPage(host), fits: ['page'], perm: 'collect:read' }], // i18n: 旧版框架只认 title
  slots: { 'downloads.app': createPart(host) }
})

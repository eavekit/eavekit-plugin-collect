import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { readdirSync } from 'node:fs'
import { register } from 'node:module'
import { test } from 'node:test'

// 检查时不装 eavekit-web，给最小的替身。认不认得由框架那边拿真的再查一遍
const stub = 'data:text/javascript,' + encodeURIComponent('export const definePlugin = x => x; export const reactive = x => x; export const h = (tag, more, inside) => ({ tag, more, inside }); export const watch = () => {}; export const [onMounted, onUnmounted] = []')
// 取文字的那份用 vendor 里真的
const vendor = new URL('../vendor/', import.meta.url), file = readdirSync(vendor).filter(x => x.startsWith('eavekit-web-')).sort().at(-1)
const i18n = 'data:text/javascript,' + encodeURIComponent(execFileSync('tar', ['-xzOf', file, 'package/i18n.js'], { cwd: vendor, encoding: 'utf8' }))
const fake = JSON.stringify({ 'eavekit-web': stub, vue: stub, 'eavekit-web/i18n.js': i18n })
register('data:text/javascript,' + encodeURIComponent(`const fake = ${fake}; export const resolve = (name, at, next) => fake[name] ? { url: fake[name], shortCircuit: true } : next(name, at)`))
const { collectPlugin, createCollect, size, told } = await import('./index.js'), { words } = await import('./text.js'), { default: collect } = await import('./page.js')

test('报名字和版本', () => {
  assert.deepEqual(collectPlugin(), { name: 'collect', protocol: '0.1', blocks: [], slots: {} })
})
test('大小和每种字段写成人看的', () => {
  assert.deepEqual([500, 2048, 11276183, 512 << 20].map(size), ['500 B', '2 KB', '10.8 MB', '512 MB'])
  const no = { key: 'n', name: '第几节', kind: 'number' }, at = { key: 'at', name: '开始', kind: 'clock' }
  assert.deepEqual(['a', 'b'].map(x => told({ kind: 'choice', said: { a: '甲' } }, x)), ['甲', 'b'])
  assert.equal(told({ kind: 'build' }, { version: '1.0', platform: 'web' }), '1.0，web')
  assert.equal(told({ kind: 'group', fields: [no, at] }, { n: 0 }), '第几节 0，开始 无')
  assert.equal(told({ kind: 'rows', fields: [no, at] }, [{ n: 1, at: '08:00' }, { n: 2, at: '09:00' }]), '1 08:00；2 09:00')
  assert.deepEqual(['rows', 'group', 'build'].map(kind => told({ kind, fields: [no] }, '甲')), ['"甲"', '"甲"', '"甲"'])
  assert.deepEqual([told({ kind: 'text' }, { n: 1 }), told({ kind: 'text' }, [1]), told({ kind: 'rows', fields: [no] }, [1])], ['{"n":1}', '[1]', '[1]'])
  assert.deepEqual([told({ kind: 'text' }, null), told({ kind: 'rows', fields: [] }, [])], ['无', '无'])
})
test('英文站点：内容和报错都换', () => {
  const at = { key: 'at', name: 'Start', kind: 'clock' }, t = words({ lang: 'en' })
  assert.deepEqual([told({ kind: 'group', fields: [at, at] }, {}, t), told({ kind: 'rows', fields: [at] }, [], t)], ['Start None, Start None', 'None'])
  assert.throws(() => createCollect({ api: {}, lang: 'en' }).save('{'), /Invalid JSON/)
})
test('接着往后取，不重；换了一种以后，先前那次晚到的不要', async () => {
  const wait = [], c = createCollect({ api: { get: (path, { after }) => new Promise(done => wait.push(rows => done({ rows: rows.map(id => ({ id })), more: true, path, after }))) } })
  const first = c.list(1)
  wait[0]([3, 2]); await first
  const next = c.list(1, true)
  wait[1]([2, 1]); await next
  assert.deepEqual(c.s.rows.map(r => r.id), [3, 2, 1])
  const late = c.list(1), now = c.list(2)
  wait[3]([9]); wait[2]([1]); await Promise.all([late, now])
  assert.deepEqual(c.s.rows.map(r => r.id), [9])
})
test('写错的 JSON 先说清楚，改的时候只带能改的几样', () => {
  const c = createCollect({ api: {} })
  assert.throws(() => c.save('{"app": '), /JSON/)
  assert.deepEqual(Object.keys(JSON.parse(c.text({ id: 1, app: 'a', name: 'b', title: '丙', label: 'k', fields: [], limits: {}, open: true, fresh: 3 }))), ['app', 'name', 'title', 'label', 'fields', 'limits'])
})
test('放在软件页里的一栏：组件不变，同一个软件重画不会换掉；没权限不去取', async () => {
  let may = false, asked = 0
  const box = { forms: [{ app: 'a', fresh: 2 }, { app: 'b', fresh: 0 }, { app: 'a', fresh: 1 }], keys: [{ app: 'c' }], stops: [] }
  const { slots } = collect({ can: () => may, api: { get: async () => { asked++; return box } } }), part = slots['downloads.app']
  assert.deepEqual([part.can(), part.apps(), asked], [false, [], 0])
  may = true
  part.apps(); part.apps(); await null; await null
  assert.deepEqual([part.can(), part.apps(), asked], [true, ['a', 'b', 'c'], 1])
  assert.deepEqual(['a', 'b', 'c', 'd'].map(part.badge), [3, 0, 0, 0])
  const props = { app: 'a' }, draw = part.component.setup(props), first = draw().tag
  assert.equal(draw().tag, first)
  props.app = 'b'
  assert.notEqual(draw().tag, first)
  props.app = 'a'
  assert.equal(draw().tag, first)
})

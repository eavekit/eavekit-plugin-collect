<img src="docs/banner.svg" width="100%" alt="收集：愿意帮忙的人，把内容交得放心">

# 收集

简体中文 | [English](README.en.md)

[![版本](https://img.shields.io/badge/%E7%89%88%E6%9C%AC-0.1.3-blue)](https://github.com/eavekit/eavekit-plugin-collect/releases/latest)
[![测试](https://github.com/eavekit/eavekit-plugin-collect/actions/workflows/check.yml/badge.svg?event=pull_request)](https://github.com/eavekit/eavekit-plugin-collect/actions/workflows/check.yml)
[![框架](https://img.shields.io/badge/%E6%A1%86%E6%9E%B6-%E2%89%A5%200.1.32-blue)](https://github.com/eavekit/eavekit/releases)
[![Python](https://img.shields.io/badge/Python-%E2%89%A5%203.12-blue)](https://www.python.org/downloads/)

接收软件用户自愿提交的内容，支持字段校验、来源验证、撤回和到期删除。

## 做什么

- 每个软件可以有多个收集项，分别定义字段、数量和保留时间，无需修改代码。
- 每个字段都有校验规则，不支持上传文件，也没有不校验的字段类型。不接收学号、手机号等长数字和网址。
- 支持收集网页结构，其中的文字需要先替换为编号，服务器再次检查，发现任何未替换的文字时整份不接收。
- 正式版打包时放入独立的密钥，提交的内容带有签名，可以识别是否由软件提交。某个版本的密钥泄露时，可以单独停用该版本。
- 相同的内容合并为一条，只记录提交的人数。处理后点击“标为完成”，内容立即删除。
- 提交者获得一张回执，可以撤回，也可以查询处理结果。
- 界面支持简体中文和英文。

不支持：识别和记录提交者身份。收到的内容只作为文字保存，不会运行。安装包中的密钥可以被提取，因此签名只能阻止大部分无关提交，是否采用仍需站长查看后决定。

## 安装和开关

需要协议 0.1、框架 0.1.32，支持 SQLite、PostgreSQL、MySQL 和 MariaDB，创建插件时无需参数，支持多个进程。

```bash
pip install vendor/*.whl
```

```python
kit = Kit(Site(), [Collect()])
```

1. 网关将对外的 `/give/` 转发到插件的 `/collect/give/`，只允许 `/give/软件/收集` 及其后的 `/state`、`/withdraw`，只允许 GET 和 POST。不转发 Cookie，不记录访问日志，并限制每秒请求数。
2. 网关需要将访客的地址传给站点，否则单个网络的数量限制会按所有人合计。
3. 填写 `collect_url`，例如 `https://www.example.com/give`，页面上才会显示完整的地址。
4. 在“收集”页点击“添加收集项”，确认无误后点击“启用”。新添加的收集项默认停用。
5. 需要验证来源时，点击“创建总密钥”，按[验证来源](#验证来源)放入打包流程。

对外的地址不检查来源网页，也不返回跨域响应头；需要由网页直接提交时，由站点设置允许。

安装了插件管理的站点，在后台安装后即可使用。自行接入页面时：

```js
import collect from 'eavekit-collect-web/page.js'
```

将 `collect(host)` 放进 `createKit` 的 `plugins`。

插件还在 `downloads.app` 中提供一栏，供软件管理页面使用：

- `component` 通过属性 `app` 传入软件名，只管理该软件。
- `apps()` 返回收集项涉及的软件，尚未加载时为空，加载后页面自动更新。
- `badge(app)` 返回该软件未处理的数量。
- `can()` 为假时不显示这一栏。

停用：先在页面上停用每个收集项；或从清单中移除插件，然后重启，对外的地址随之停用。

### 定义收集项

一个收集项是一段 JSON，在页面中粘贴。完整的例子见 [examples/school.json](examples/school.json)。

```json
{
  "app": "my-app", "name": "feedback", "title": "用户反馈", "label": "kind",
  "fields": [
    {"key": "kind", "name": "类型", "kind": "choice", "choices": ["无法使用", "功能建议"], "same": true},
    {"key": "text", "name": "内容", "kind": "text", "most": 200, "same": true},
    {"key": "app", "name": "软件", "kind": "build", "must": false}
  ],
  "limits": {"each": 200, "total": 2000, "days": 180}
}
```

- `label` 指定在列表中作为名称的字段，该字段必填并且设置了 `same`，类型为 `text`、`choice` 或 `host`。
- 设置了 `same` 的字段全部相同时，合并为一条。
- 不填写 `must` 时为必填。

| `kind` | 接收的内容 |
|---|---|
| `text` | 一行文字，最多 `most` 个字，不超过 200。不接收连续五位数字、`@`、`<`、`>` 和 `://` |
| `choice` | `choices` 中的一项。`said` 可以为每个选项设置后台显示的名称，例如 `{"auto": "自动识别"}` |
| `number` | 整数，从 `least` 到 `most` |
| `host` | 协议加域名，可以带端口，不能带路径 |
| `path` | 网址中的路径，最多 200 字，不含参数，不接收连续五位数字和 40 字以上的单段 |
| `clock` | 时间，例如 `08:00` |
| `build` | `{"version": "1.0.0", "platform": "windows"}`，带有签名时需要与签名中的一致 |
| `shape` | 替换过文字的网页结构，最多 `most` 个字符。`names` 为编号的名称，填写“课程”时接收“课程1”到“课程999”；`keep` 为原样保留的词；`times` 表示保留星期、节次、周次和两位以内的数字 |
| `group` | 一组字段，写在 `fields` 中 |
| `rows` | 多行相同结构的内容，最多 `most` 行，每行的字段写在 `fields` 中 |

`shape` 只接收表格和 `div`、`span`、`p`、`br`、`hr`、`ul`、`li`，属性只接收 `id`、`class`、`rowspan`、`colspan`，写法与浏览器的 `outerHTML` 相同，转义只接受 `&nbsp;`、`&amp;`、`&lt;`、`&gt;`。符号只接收 [shape.py](eavekit_collect/shape.py) 中 `SIGNS` 列出的：部分文字外观与汉字或数字相似但属于符号，因此提交方也需要按该列表替换。

| `limits` | 默认 | 说明 |
|---|---|---|
| `bytes` | 65536 | 每份的字节数上限，不能更大 |
| `each`、`total` | 200、2000 | 已验证来源的内容，单个网络和合计每天接收的份数。IPv6 按 /64 网段算一个网络 |
| `loose_each`、`loose_total` | 10、50 | 未验证来源的内容，单独计算 |
| `waiting` | 2000 | 未处理的达到该数量时停止接收，处理部分内容后恢复 |
| `samples` | 3 | 每条最多保留几份不同的内容 |
| `days` | 180 | 从提交之日起的最长保留天数。多人提交相同内容时，按最后一次提交计算 |

已合并且没有另存内容的不计入份数，单独计数，最多为份数的十倍。

### 接入软件

1. 先 `GET` 地址，得到 `{"open": true, "version": 1, "max": 65536, "now": 1798261200}`。启用时再询问用户是否愿意提交，并在提交之前显示全部内容。
2. `POST` 同一个地址，请求体为 JSON，返回 `{"receipt": "…"}`，回执只保存在用户的设备上。
3. 携带 `{"receipt": "…"}` 向末尾加上 `/state` 的地址发送 `POST`，得到 `new`、`done`（包含站长填写的 `note`）或 `gone`。
4. 向末尾加上 `/withdraw` 的地址发送 `POST` 时撤回，返回 204。

已撤回、已到期和不存在的回执都返回 `gone`，不区分原因。

| 状态码 | 说明 |
|---|---|
| 401 | 签名错误、已过期、已使用过，或该版本已停用 |
| 413 | 内容过大 |
| 422 | 有字段不符合要求，`field` 为对应的字段，内容没有保存 |
| 429 | 今天接收的数量已达到上限 |
| 503 | 已停止接收 |

### 验证来源

总密钥为 64 位十六进制，还原为 32 个字节后使用。只放在打包流程中，不要放入仓库和安装包。打包时计算以下两项并放入安装包：

```
这一版的密钥 = HMAC-SHA256(总密钥, "软件/版本/平台")
请求头的名字 = "X-" + HMAC-SHA256(总密钥, "软件/header") 的十六进制前 12 位
```

`POST` 时携带该请求头，内容为 `版本/平台;秒数;随机数;签名`。秒数以 `now` 为基准推算，误差在 10 分钟以内；随机数为 32 位小写十六进制，不能重复使用。签名是用该版本的密钥（32 个原始字节）对下面的内容计算 HMAC-SHA256，写成小写十六进制：

```
"give1\n" + "软件/收集\n" + 版本/平台 + "\n" + 秒数 + "\n" + 随机数 + "\n" + 请求体的 SHA-256
```

可以用 [tests/test_collect.py](tests/test_collect.py) 中 `test_signature_as_agreed` 的例子核对计算结果。没有携带该请求头的内容仍然接收，标记为未验证来源。

更换总密钥时先创建新密钥，两个密钥可以同时使用。旧密钥吊销后，使用它打包的版本也标记为未验证来源。

## 依赖

没有必须安装的插件。

- 必需：`vault`，用于加密总密钥和计算当天的标记；`step_up`，修改收集项、创建和吊销密钥、删除收集项之前重新验证身份。
- 可选：`people`，创建总密钥时通知有管理权限的人。
- 提供给其他插件：在 `monitor.checks` 中报告已启用但停止接收的收集项及原因，以及无法解密的总密钥。
- 提供给其他页面：前端的 `downloads.app`，见[安装和开关](#安装和开关)。

## 设置

| 键 | 名称 | 默认 | 说明 |
|---|---|---|---|
| `collect_url` | 公开地址 | 空 | 例如 `https://www.example.com/give`，用于生成页面上的接口地址，不影响接收 |
| `collect_space` | 总容量上限 | 512 | 单位 MB，1 到 10240，只计算收到的内容，不含回执，达到上限后停止接收新内容 |

## 权限

| 键 | 能做什么 | 建议给谁 |
|---|---|---|
| `collect:read` | 查看收集内容 | 管理员 |
| `collect:manage` | 管理收集项、内容和密钥 | 站长 |

## 接口

| 接口 | 谁能调 | 做什么 |
|---|---|---|
| `GET /collect` | `collect:read` | 返回收集项、各自的数量和已有的密钥 |
| `POST /collect/forms` | `collect:manage`，需要重新验证 | 添加收集项，已存在时更新字段和限制，已收到的内容不变 |
| `POST /collect/forms/{id}/switch` | `collect:manage` | 启用或停用，由 `open` 指定 |
| `POST /collect/forms/{id}/remove` | `collect:manage`，需要重新验证 | 删除收集项和收到的全部内容 |
| `GET /collect/forms/{id}/items` | `collect:read` | 列出收到的内容，未处理的在前，每次 50 条，`after` 为跳过的数量 |
| `GET /collect/items/{id}` | `collect:read` | 返回一条中保留的内容 |
| `POST /collect/items/{id}/done` | `collect:manage` | 标为完成，内容立即删除，`note` 填写处理所在的版本 |
| `POST /collect/items/{id}/remove` | `collect:manage` | 删除整条 |
| `POST /collect/keys` | `collect:manage`，需要重新验证 | 为软件创建总密钥，全文只返回一次，最多两个 |
| `POST /collect/keys/{id}/remove` | `collect:manage`，需要重新验证 | 吊销总密钥 |
| `POST /collect/stops` | `collect:manage` | 停用或恢复一个版本 |
| `GET /collect/give/{app}/{name}` | 公开 | 查询是否接收 |
| `POST /collect/give/{app}/{name}` | 公开 | 提交一份内容，返回回执 |
| `POST /collect/give/{app}/{name}/state` | 公开，凭回执 | 查询处理结果 |
| `POST /collect/give/{app}/{name}/withdraw` | 公开，凭回执 | 撤回 |

## 数据表

| 表 | 存什么 | 有没有个人信息 |
|---|---|---|
| `collect_form` | 每个收集项的字段和限制 | 没有 |
| `collect_key` | 已加密的总密钥 | 没有 |
| `collect_stop` | 已停用的版本 | 没有 |
| `collect_item` | 每条的名称、来源验证结果和处理所在的版本 | 取决于收集的内容 |
| `collect_body` | 收到的内容 | 取决于收集的内容，不包含提交者 |
| `collect_receipt` | 回执的哈希 | 没有 |
| `collect_seen` | 单个网络当天提交的份数，地址只保存带密钥的摘要，第二天删除 | 无法从摘要识别个人 |
| `collect_once` | 使用过的随机数，半小时后删除 | 没有 |

后五张表不进入备份：表的说明为“不进备份”，由备份插件跳过。使用 PostgreSQL 时，需要备份插件 0.2.12 或更高版本；版本过低时，告警中会提示更新。使用其他方式备份 PostgreSQL 时，用 `pg_dump --exclude-table-data='collect_(item|body|receipt|seen|once)'` 跳过。复制整个数据目录、归档日志（WAL）和从库无法跳过。SQLite 备份整个文件，也无法跳过。

提交成功的内容在数据库异常终止（例如断电）后仍然保留。`collect_seen` 和 `collect_once` 只保存很短时间，在 PostgreSQL 中为不记录日志的表，异常终止后会清空：当天的份数重新计算，不影响已收到的内容。

## 停用和移除

停用后数据表保留，对外的地址停用，到期的内容也不再自动删除。因此不再使用时，先在页面上删除每个收集项，再移除插件，最后删除这八张表。

## 升级记录

### 0.1.3

各版本的更新内容、升级方法和能否回退，见 [CHANGELOG.md](CHANGELOG.md)。

## 开发

```bash
pip install vendor/*.whl
pip install --find-links vendor -e '.[dev]'
pytest && (cd web && node --test)
```

使用 PostgreSQL、MySQL 或 MariaDB 测试时，会清空目标数据库，只能指向专用的空库：

```bash
EAVEKIT_TEST_DB=postgresql+psycopg://用户:密码@127.0.0.1/空库 pytest
```

[测试方法](https://github.com/eavekit/eavekit/blob/main/docs/test-a-plugin.md) · [发版方法](https://github.com/eavekit/eavekit/blob/main/docs/release.md)

## 许可证

[Apache-2.0](LICENSE)

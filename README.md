<img src="docs/banner.svg" width="100%" alt="收集：愿意帮忙的人，把内容交得放心">

# 收集

接收软件用户自愿提交的内容，支持字段校验、来源验证、撤回和到期删除。收哪些字段由站长定义，未定义的一律不接收。

## 做什么

- 一个软件能有几种收集，每种单独定字段、份数和留多久，不用改代码
- 每个字段都有查法，没有传文件，也没有“随便什么都行”的一种。学号、手机号这样的长数字和网址不收
- 网页结构能收，但里面的文字要先换成编号，这边再查一遍，有一个没遮住的字就整份不收
- 正式版打包时放进一把自己的密钥，交来的内容带签名，看得出是不是软件交的。哪一版的密钥漏了就停哪一版
- 一样的合成一条，只记几个人交过。处理好了点“标为完成”，内容马上删
- 交的人拿到一张回执，能撤回，也能问做好了没有

不做的：不认人，不记是谁交的。不运行收来的任何东西，只当文字放。安装包里的密钥拆得出来，所以签名只挡大部分乱传，要不要用仍由站长看过再定。

## 安装和开关

```bash
pip install vendor/*.whl
```

```python
kit = Kit(Site(), [Collect()])
```

1. 网关把对外的 `/give/` 转到这个插件的 `/collect/give/`，只放行 `/give/软件/收集`，和它后面的 `/state`、`/withdraw`，只放行 GET 和 POST。不转 Cookie，不记访问日志，另外限每秒几次。
2. 网关要把访客的地址传给站点，不然一个网络的份数会算到所有人头上。
3. 填上 `collect_url`，例如 `https://www.example.com/give`，页面上才有完整的地址。
4. 在“收集”页点“添加收集项”，核对没错再点“启用”。新添加的尚未启用。
5. 要验证来源的，点“创建总密钥”，照下面放进打包的流程。

需要协议 0.1，数据库用 SQLite、PostgreSQL、MySQL、MariaDB 都行，不用参数，开几个进程都行。对外的地址不看来源网页，也不带跨域的头；要让网页直接交，由站点放行。

不要它：先在页面上把每个收集项都停用。或者从清单里去掉，重启，对外的地址就没有了。

页面用现成的：`import collect from 'eavekit-collect-web/page.js'`，把 `collect(host)` 放进 `createKit` 的 `plugins`。它还往 `downloads.app` 放了一栏，给软件管理页用：`component` 用属性 `app` 传软件名，只管这一个软件；`apps()` 是收集里有哪些软件，没取到时先是空的，取到了页面跟着变；`badge(app)` 是这个软件有几条没处理；`can()` 是假的就不要放。

### 定收什么

一个收集项是一段 JSON，在页面上贴进去。完整的例子在 [examples/school.json](examples/school.json)。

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

`label` 是列表里拿哪个字段当名字，要必填、写 `same`，是 `text`、`choice` 或 `host`。写了 `same` 的字段都一样，就合成一条。`must` 不写就是必填。

| `kind` | 收什么 |
|---|---|
| `text` | 一行文字，最多 `most` 个字，不超过 200。连着五位数字、`@`、`<`、`>` 和 `://` 不收 |
| `choice` | `choices` 里的一个。`said` 能给每个选项写一个后台看的名字，例如 `{"auto": "自动识别"}` |
| `number` | 整数，从 `least` 到 `most` |
| `host` | 协议加域名，能带端口，不能带路径 |
| `path` | 网址里的路径，最多 200 字，没有参数，连着五位数字和 40 字以上的一段不收 |
| `clock` | `08:00` 这样的时间 |
| `build` | `{"version": "1.0.0", "platform": "windows"}`，带了签名的要和签名里的一样 |
| `shape` | 遮过的网页结构，最多 `most` 个字符。`names` 是编号的名字，写了“课程”就收“课程1”到“课程999”；`keep` 是整段照留的词；`times` 是星期、节次、周次和两位以内的数字照留 |
| `group` | 一组，里面的写在 `fields` |
| `rows` | 几行一样的，最多 `most` 行，每行有哪些写在 `fields` |

`shape` 只收表格和 `div`、`span`、`p`、`br`、`hr`、`ul`、`li`，属性只收 `id`、`class`、`rowspan`、`colspan`，写法和浏览器的 `outerHTML` 一样，转义只有 `&nbsp;`、`&amp;`、`&lt;`、`&gt;`。符号只收 [shape.py](eavekit_collect/shape.py) 里 `SIGNS` 列出来的：有些字长得像汉字或数字，却算符号，所以交的一方也要照这张单子遮。

| `limits` | 默认 | 是什么 |
|---|---|---|
| `bytes` | 65536 | 一份最多多少字节，不能更大 |
| `each`、`total` | 200、2000 | 核对过来源的，一个网络、一共，一天各收几份 |
| `loose_each`、`loose_total` | 10、50 | 没核对来源的，单独算 |
| `waiting` | 2000 | 没处理的到了这么多条就停收，处理几条再接着收 |
| `samples` | 3 | 一条里最多留几份不一样的 |
| `days` | 180 | 从交来那天起最多留几天。几个人交了一样的内容，跟着最后那个人算 |

合成一条、没有另存内容的不占份数，另外数，最多是份数的十倍。

### 软件怎么接

先 `GET` 地址，得到 `{"open": true, "version": 1, "max": 65536, "now": 1798261200}`，开着才问用户愿不愿意，交之前把全部内容给他看。`POST` 同一个地址，请求体是 JSON，返回 `{"receipt": "…"}`，只存在用户那边。

带着 `{"receipt": "…"}` 去 `POST` 后面加 `/state` 的地址，得到 `new`、`done`（另带站长写的 `note`）或 `gone`；加 `/withdraw` 的是撤回，返回 204。撤回了、到期了、没有这张回执，都是 `gone`，不分是哪种。

| 状态码 | 意思 |
|---|---|
| 401 | 签名不对、过时、用过了，或者这一版停了 |
| 413 | 太大 |
| 422 | 有字段不合格，`field` 是哪一个，没有存 |
| 429 | 今天收得太多了 |
| 503 | 停收了 |

### 来源怎么验

总密钥是 64 位十六进制，还原成 32 个字节再用。只放在打包的流程里，不进仓库，不进安装包。打包时算出两样放进去：

```
这一版的密钥 = HMAC-SHA256(总密钥, "软件/版本/平台")
请求头的名字 = "X-" + HMAC-SHA256(总密钥, "软件/header") 的十六进制前 12 位
```

`POST` 时带上这个请求头，内容是 `版本/平台;秒数;随机数;签名`。秒数从 `now` 往后推，前后差 10 分钟以内；随机数是 32 位小写十六进制，用过的不收。签名是用这一版的密钥（32 个原始字节）算下面这段的 HMAC-SHA256，写成小写十六进制：

```
"give1\n" + "软件/收集\n" + 版本/平台 + "\n" + 秒数 + "\n" + 随机数 + "\n" + 请求体的 SHA-256
```

算得对不对，拿 [tests/test_collect.py](tests/test_collect.py) 里 `test_signature_as_agreed` 的例子对一遍。没带这个头的照样收，算没核对来源。换总密钥时先发新的一把，两把同时能用，旧的作废以后，用它打的包也算没核对来源。

## 依赖

- 必须有的：`vault`，封住总密钥，算当天的标记；`step_up`，改收什么、发和作废密钥、删一种收集之前重新验证。
- 有就用的：`people`，发了总密钥时给能管的人发通知。
- 往 `monitor.checks` 放了：哪种收集开着却停收了，为什么；哪把总密钥解不开。
- 给别的页面用的：前端的 `downloads.app`，见上面。

## 设置

| 键 | 名字 | 默认 | 说明 |
|---|---|---|---|
| `collect_url` | 公开地址 | 空 | 例如 `https://www.example.com/give`，用于生成页面上的接口地址，不影响接收 |
| `collect_space` | 总容量上限 | 512 | 单位 MB，1 到 10240，达到上限后停止接收 |

## 权限

| 键 | 能做什么 | 建议给谁 |
|---|---|---|
| `collect:read` | 查看收集内容 | 管理员 |
| `collect:manage` | 管理收集项、内容和密钥 | 站长 |

## 接口

| 接口 | 谁能调 | 做什么 |
|---|---|---|
| `GET /collect` | `collect:read` | 有哪几种收集、各有多少、有哪些密钥 |
| `POST /collect/forms` | `collect:manage`，要重新验证 | 加一种，已经有的就换字段和限制。收来的不变 |
| `POST /collect/forms/{id}/switch` | `collect:manage` | `open` 是收不收 |
| `POST /collect/forms/{id}/remove` | `collect:manage`，要重新验证 | 删掉一种和收来的全部内容 |
| `GET /collect/forms/{id}/items` | `collect:read` | 收来的，没处理的在前，一次 50 条，`after` 是跳过前几条 |
| `GET /collect/items/{id}` | `collect:read` | 一条里留着的内容 |
| `POST /collect/items/{id}/done` | `collect:manage` | 做好了，内容马上删，`note` 写做在哪一版 |
| `POST /collect/items/{id}/remove` | `collect:manage` | 整条删掉 |
| `POST /collect/keys` | `collect:manage`，要重新验证 | 给一个软件发一把总密钥，全文只返回这一次，最多两把 |
| `POST /collect/keys/{id}/remove` | `collect:manage`，要重新验证 | 作废一把 |
| `POST /collect/stops` | `collect:manage` | 停掉一版，或者放回来 |
| `GET /collect/give/{app}/{name}` | 谁都能 | 现在收不收 |
| `POST /collect/give/{app}/{name}` | 谁都能 | 交一份，返回回执 |
| `POST /collect/give/{app}/{name}/state` | 有回执的 | 做好了没有 |
| `POST /collect/give/{app}/{name}/withdraw` | 有回执的 | 撤回 |

## 数据表

| 表 | 存什么 | 有没有个人信息 |
|---|---|---|
| `collect_form` | 每种收集的字段和限制 | 没有 |
| `collect_key` | 封着的总密钥 | 没有 |
| `collect_stop` | 停掉的版本 | 没有 |
| `collect_item` | 每一条的名字、来源核对过没有、做在哪一版 | 看收什么 |
| `collect_body` | 收来的内容 | 看收什么，没有是谁交的 |
| `collect_receipt` | 回执的哈希 | 没有 |
| `collect_seen` | 当天一个网络交了几份，地址只存带密钥的摘要，第二天删 | 摘要认不出是谁 |
| `collect_once` | 用过的随机数，半小时后删 | 没有 |

后五张不进备份：PostgreSQL 里是不记日志的表，MySQL 和 MariaDB 里表的说明写着“不进备份”，由备份插件跳过。代价是数据库异常重启时，PostgreSQL 会清空它们，没处理的要请人再交。SQLite 是整个文件一起备份的，跳不过。

## 停用和移除

去掉插件后，表都在，对外的地址没有了，到期的也不再自己删。所以不用了要先在页面上删掉每一种收集，再去掉插件，删这八张表。

## 升级记录

### 0.1.1

页面、设置和报错的文字统一成常用说法，例如“存”改成“保存”，“作废”改成“吊销”。

接口、表和收集的规则都没变，没有升级步骤，能直接退回 0.1.0。

### 0.1.0

第一版，没有升级步骤。

## 动手改

```bash
pip install vendor/*.whl
pip install --find-links vendor -e '.[dev]'
pytest && (cd web && node --test)
```

换成 PostgreSQL、MySQL 或 MariaDB 再测一遍。会清空那个库，只能指向专门测试用的空库：

```bash
EAVEKIT_TEST_DB=postgresql+psycopg://用户:密码@127.0.0.1/空库 pytest
```

[怎么测](https://github.com/eavekit/eavekit/blob/main/docs/test-a-plugin.md) · [怎么发版](https://github.com/eavekit/eavekit/blob/main/docs/release.md)

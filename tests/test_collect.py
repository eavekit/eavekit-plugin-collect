import json
import os
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import PAGE, SCHOOL, one
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from eavekit_collect import service, store

MASTER = bytes(range(32))


def test_signature_as_agreed():
    """和软件那边约定的例子，两边都要算出一样的。"""
    assert service.head_of(MASTER, "dawn-tick") == "X-9a873c70dacc"
    for build, key, mark in (
        ("0.17.0/windows", "42f98439aeab09d9743f55ccd192eb6c6c0250ba1b095c89d8cc346a4075688d", "7d2fa0fbb7ffd8a729fd14b897f10fe4792b1c0bdd4d1242bec0a6a4e6251d75"),
        ("0.17.0-beta.1/windows", "bcb9ccf719356ec6dc2bf054ceef95b31c8b08f58cd2aa312a16c5bd5709fee6", "be7b7a41a568b6bb2259a371cb5f86d70b5acb40d3d8ca6e243c9d781971b057"),
    ):
        assert service.key_of(MASTER, "dawn-tick", build).hex() == key
        assert service.sign(MASTER, "dawn-tick", "school", build, "1798261200", f"{1:032x}", b'{"version":1}') == mark


def test_whole_way(ready):
    master = ready.key()
    assert ready.out.get(ready.door).json() == {"open": True, "version": 1, "max": 65536, "now": 1798261200}
    got = ready.give(master)
    assert got.status_code == 201
    slip = got.json()["receipt"]
    assert ready.ask(slip).json() == {"state": "new"}
    (row,) = ready.items()
    assert (row["label"], row["sure"], row["people"], row["done"]) == ("某某大学", True, 1, False)
    (held,) = ready.web.get(f"/collect/items/{row['id']}").json()["bodies"]
    assert held["data"] == one() and held["build"] == "0.17.0/windows"
    ready.web.post(f"/collect/items/{row['id']}/done", json={"note": "预设 0.4.0"})
    assert ready.ask(slip).json() == {"state": "done", "note": "预设 0.4.0"}
    assert ready.rows(store.body) == [] and ready.items()[0]["done"]
    assert ready.give(master).status_code == 201 and len(ready.items()) == 2  # 做好以后又有人交，另起一条


def test_starts_closed(world):
    world.form()
    assert world.out.get(world.door).json()["open"] is False
    assert world.give().status_code == 503 and world.out.get("/collect/give/dawn-tick/none").status_code == 404


@pytest.mark.parametrize("field,value", [
    ("version", 2), ("version", True), ("school", ""), ("school", "长" * 41), ("school", "学号 20240101"), ("school", "a@b.c"), ("school", "一\n二"), ("host", "https://a.cn/x?y=1"),
    ("host", "ftp://a.cn"), ("host", "https://a:b@c.cn"), ("system", "unknown"), ("by", "hand"), ("entry", "/a?x=1"), ("entry", "/a;jsessionid=1"), ("entry", "/s/20240101"),
    ("page", ""),    ("page", "<td>张三</td>"), ("page", None), ("app", {"version": "1"}), ("app", {"version": "1", "platform": "windows", "id": "1"}), ("app", "0.17.0/windows"),
])
def test_bad_field_is_named_and_nothing_is_kept(ready, field, value):
    got = ready.give(**{field: value})
    assert got.status_code == 422 and got.json()["field"] == field
    assert ready.items() == [] and ready.rows(store.seen) == []


def test_inside_and_extra(ready):
    assert ready.give(mapping={"headerRow": "1"}).json()["field"] == "mapping.headerRow"
    assert ready.give(periods=[{"periodNo": 1, "start": "8:00", "end": "08:45"}]).json()["field"] == "periods.start"
    assert ready.give(periods=[{"periodNo": 1, "start": "08:00", "end": "08:45"}] * 25).json()["field"] == "periods"
    assert ready.give(name="张三").status_code == 422
    assert ready.give(entry="/jwglxt/kbcx/index.html", host="http://jw.example.edu.cn:8080", periods=[{"periodNo": 1, "start": "08:00", "end": "08:45"}]).status_code == 201


@pytest.mark.parametrize("raw", [b"", b"[]", b"1", b"{", b"\xff", b'{"version":NaN}', b'{"version":1.0}', b"[" * 60000, b'{"version":1,"version":1}'])
def test_not_even_json(ready, raw):
    assert ready.out.post(ready.door, content=raw).status_code == 422


def test_same_key_twice_is_refused(ready):
    raw = json.dumps(one(), ensure_ascii=False)
    assert ready.give(raw=(raw[:-1] + ', "school": "另一所"}').encode()).status_code == 422


def test_too_big(ready):
    assert ready.out.post(ready.door, content=b" " * 65537).status_code == 413
    ready.form(limits={"bytes": 1024})
    assert ready.give(page=PAGE * 5).status_code == 413


def test_wrong_signatures(ready):
    master, raw, now = ready.key(), json.dumps(one()).encode(), int(ready.site.clock.timestamp())
    (name, good), = ready.head(master, raw).items()
    build, at, nonce, mark = good.split(";")
    for bad in ("x", ";;;", f"0.17.0/android;{at};{nonce};{mark}", f"{build};{int(at) + 1};{nonce};{mark}", f"{build};{at};{99:032x};{mark}",
                good[:-1] + ("0" if good[-1] != "0" else "1")):
        assert ready.give(raw=raw, head={name: bad}).status_code == 401
    assert ready.give(raw=raw + b" ", head={name: good}).status_code == 401
    for off in (-601, 601):
        assert ready.give(raw=raw, head=ready.head(master, raw, at=now + off)).status_code == 401
    assert ready.items() == []
    assert ready.give(raw=raw, head={name: good}).status_code == 201
    assert ready.give(raw=raw, head={name: good}).status_code == 401  # 用过了
    other = ready.give(raw=raw, head=ready.head(master, raw, build="0.16.0/windows"))
    assert other.status_code == 422 and other.json()["field"] == "app"  # 签名里的版本和内容里写的不一样


def test_stop_one_build(ready):
    master, stop = ready.key(), {"app": "dawn-tick", "build": "0.17.0/windows"}
    ready.web.post("/collect/stops", json=stop | {"off": True})
    assert ready.look()["stops"] == [stop] and ready.give(master).status_code == 401
    app = {"version": "0.17.0-beta.1", "platform": "windows"}
    raw = json.dumps(one(app=app)).encode()
    assert ready.give(raw=raw, head=ready.head(master, raw, build="0.17.0-beta.1/windows")).status_code == 201
    ready.web.post("/collect/stops", json=stop | {"off": False})
    assert ready.give(master).status_code == 201


def test_two_keys_then_drop_the_old(ready):
    old, new = ready.key(), ready.key()
    assert ready.web.post("/collect/keys", json={"app": "dawn-tick"}).status_code == 409
    assert ready.give(old).status_code == ready.give(new).status_code == 201
    ready.web.post(f"/collect/keys/{ready.look()['keys'][0]['id']}/remove")
    assert ready.give(old).status_code == 201  # 名字认不出来了，按没核对来源算
    assert sorted((r["sure"], r["people"]) for r in ready.items()) == [(False, 1), (True, 2)]
    assert old.hex() not in json.dumps(ready.look()) and old.hex() not in str(ready.rows(store.key))


def test_same_school_is_one_row(ready):
    """一样的只记次数，不一样的最多留三份。"""
    master = ready.key()
    for n in (1, 1, 2, 3, 4):
        assert ready.give(master, page=f"<td>课程{n}</td>").status_code == 201
    (row,) = ready.items()
    assert row["people"] == 5 and len(ready.rows(store.body)) == 3
    ready.give(master, school="另一所大学")
    assert len(ready.items()) == 2


def test_daily_share(ready):
    ready.form(limits={"each": 3, "total": 4, "loose_each": 1, "loose_total": 1})
    master = ready.key()
    schools = lambda *names, key=None: [ready.give(key, school=n).status_code for n in names]
    assert schools("甲", "乙") == [201, 429]  # 没核对来源的自己一份，占不到别人的
    assert schools("甲", "乙", "丙", "丁", key=master) == [201, 201, 201, 429]
    assert ready.give(master, school="甲").status_code == 201  # 合并的不占
    ready.site.client_ip = lambda request: "203.0.113.9"
    assert schools("丁", "戊", key=master) == [201, 429]
    assert "203.0.113.9" not in str(ready.rows(store.seen))
    ready.later(days=1)
    assert ready.rows(store.seen) == [] and ready.give(master, school="戊").status_code == 201


def test_merged_ones_are_counted_too(ready):
    ready.form(limits={"loose_each": 1, "loose_total": 1})
    assert [ready.give().status_code for _ in range(12)] == [201] * 11 + [429]


def test_full_stops_by_itself(ready):
    ready.form(limits={"waiting": 1})
    slip = ready.give().json()["receipt"]
    assert ready.out.get(ready.door).json()["open"] is False
    assert ready.give(school="另一所").status_code == 503 and ready.give().status_code == 201  # 合并的照收
    with ready.site.session() as db:
        assert "学校适配已停止接收" in ready.plugin.checks(db)["collect dawn-tick/school"]
    ready.ask(slip, "withdraw")
    ready.web.post(f"/collect/items/{ready.items()[0]['id']}/done", json={})
    assert ready.out.get(ready.door).json()["open"] is True
    with ready.site.session() as db:
        assert ready.plugin.checks(db) == {}


def test_out_of_space(ready):
    ready.site.stored["collect_space"] = 1
    ready.give()
    with ready.site.session() as db:
        db.execute(store.body.update().values(size=1 << 20))
        db.commit()
    assert ready.give(school="另一所").status_code == 503 and ready.out.get(ready.door).json()["open"] is False


def test_withdraw(ready):
    first, twin, other = (ready.give(page=p).json()["receipt"] for p in (PAGE, PAGE, "<td>课程9</td>"))
    assert ready.ask(first, "withdraw").status_code == ready.ask(first, "withdraw").status_code == 204
    assert ready.ask(first).json() == {"state": "gone"} and len(ready.rows(store.body)) == 2  # 有人交过一样的，内容还在
    ready.ask(twin, "withdraw")
    assert len(ready.rows(store.body)) == 1 and ready.items()[0]["people"] == 1
    ready.ask(other, "withdraw")
    assert ready.items() == [] == ready.rows(store.body) == ready.rows(store.receipt)
    assert ready.ask("没有这张", "withdraw").status_code == 204 and ready.ask("没有这张").json() == {"state": "gone"}


def test_receipt_only_opens_its_own(ready):
    slip = ready.give().json()["receipt"]
    ready.form(name="other")
    assert ready.out.post("/collect/give/dawn-tick/other/state", json={"receipt": slip}).json() == {"state": "gone"}
    ready.out.post("/collect/give/dawn-tick/other/withdraw", json={"receipt": slip})
    assert ready.ask(slip).json() == {"state": "new"} and slip not in str(ready.rows(store.receipt))


def test_gone_after_180_days(ready):
    old = ready.give().json()["receipt"]
    ready.later(days=100)
    new = ready.give(page="<td>课程9</td>").json()["receipt"]
    ready.web.post(f"/collect/items/{ready.items()[0]['id']}/done", json={"note": "好了"})
    ready.later(days=80, seconds=1)
    assert ready.ask(old).json() == {"state": "gone"} and ready.ask(new).json()["state"] == "done"
    ready.later(days=100)
    assert ready.items() == [] == ready.rows(store.receipt)


def test_nothing_of_mine_stays(ready):
    """合成一条的，前一个人撤回以后，列表和内容里都没有他写的。"""
    mine = ready.give(page="<td>课程1</td>", host="https://a.example.com").json()["receipt"]
    ready.give(page="<td>课程2</td>", host="https://a.example.com")
    ready.ask(mine, "withdraw")
    (row,) = ready.items()
    held = ready.web.get(f"/collect/items/{row['id']}").json()
    assert row["people"] == 1 and [b["data"]["page"] for b in held["bodies"]] == ["<td>课程2</td>"]


def test_key_that_will_not_open(ready):
    """主密钥弄错了，照样收，算没核对来源，监控里说一声。"""
    master = ready.key()
    with ready.site.session() as db:
        db.execute(store.key.update().values(secret=ready.lab.kit.service("vault").seal("别的", "00")))
        db.commit()
        assert "无法解密" in ready.plugin.checks(db)["collect key 1"]
    assert ready.give(master).status_code == 201 == ready.give(school="乙").status_code
    assert [r["sure"] for r in ready.items()] == [False, False]


def test_only_utf8(ready):
    assert ready.give(raw=json.dumps(one(), ensure_ascii=False).encode("utf-16")).status_code == 422


def test_numbers_are_not_used_again(ready):
    """开着旧的一页点“做好了”，不会删到后来的那条。"""
    ready.ask(ready.give().json()["receipt"], "withdraw")
    ready.give()
    assert ready.items()[0]["id"] == 2


def test_remove(ready):
    slip = ready.give().json()["receipt"]
    ready.web.post(f"/collect/items/{ready.items()[0]['id']}/remove")
    assert ready.ask(slip).json() == {"state": "gone"}
    ready.give(ready.key())
    ready.web.post(f"/collect/forms/{ready.look()['forms'][0]['id']}/remove")
    assert ready.look()["forms"] == [] and not any(ready.rows(t) for t in (store.item, store.body, store.receipt, store.once))


def test_who_may(ready):
    reader, nobody = ready.lab.client("collect:read"), ready.lab.client("")
    assert reader.get("/collect").status_code == 200 and nobody.get("/collect").status_code == 403 and ready.out.get("/collect").status_code == 401
    for path, body in (("/forms", SCHOOL), ("/keys", {"app": "a"}), ("/stops", {"app": "a", "build": "1/a", "off": True}), ("/forms/1/switch", {"open": True})):
        assert reader.post("/collect" + path, json=body).status_code == 403
    ready.site.verified = False
    for path, body in (("/forms", SCHOOL), ("/keys", {"app": "a"}), ("/keys/1/remove", None), ("/forms/1/remove", None)):
        assert ready.web.post("/collect" + path, json=body).status_code == 428


@pytest.mark.parametrize("change", [
    {"label": "none"}, {"label": "page"}, {"fields": [{"key": "a", "name": "甲", "kind": "text", "most": 5}], "label": "a"}, {"limits": {"bytes": 65537}},
    {"fields": SCHOOL["fields"] + [SCHOOL["fields"][0]]}, {"fields": [{"key": "a", "name": "甲", "kind": "file"}]},
    {"fields": [{"key": "a", "name": "甲", "kind": "text", "same": True}], "label": "a"},
    {"fields": [{"key": "a", "name": "甲", "kind": "text", "most": 5}, {"key": "b", "name": "乙", "kind": "text", "most": 5, "same": True}], "label": "a"},
])
def test_bad_forms(world, change):
    assert world.web.post("/collect/forms", json=SCHOOL | change).status_code == 422


def test_reading_writes_nothing(ready):
    """站点给 GET 用的是只读的连接。"""
    ready.give()
    with ready.site.engine().connect() as c:
        before = [c.execute(t.select()).all() for t in store.meta.sorted_tables]
    for path in (ready.door, "/collect", "/collect/forms/1/items", f"/collect/items/{ready.items()[0]['id']}"):
        assert ready.out.get(path, headers={"x-can": "collect:read"}).status_code == 200
    with ready.site.engine().connect() as c:
        assert before == [c.execute(t.select()).all() for t in store.meta.sorted_tables]


def test_kept_out_of_backups(world):
    marked = {t.name for t in store.meta.sorted_tables if t.comment == store.ASIDE}
    assert marked == {"collect_item", "collect_body", "collect_receipt", "collect_seen", "collect_once"}
    engine = world.site.engine()
    if engine.dialect.name == "postgresql":
        with engine.connect() as c:
            off = {r[0] for r in c.exec_driver_sql("SELECT relname FROM pg_class WHERE relkind = 'r' AND relpersistence = 'u'")}
        assert off == {"collect_seen", "collect_once"}  # 这种表在异常终止后会清空，收来的内容不能放在里面


KEPT = (store.item, store.body, store.receipt)


def back_to_the_old_tables(world):
    """变回 0.1.1 的样子：内容的表也不记日志，也没做过后来的步骤。"""
    with world.site.engine().begin() as c:
        for table in KEPT:
            c.exec_driver_sql(f"ALTER TABLE {table.name} SET UNLOGGED")
        c.exec_driver_sql("DELETE FROM plugin_migrations WHERE key = 'collect:survive_a_crash'")


def test_upgrade_keeps_what_was_received(ready):
    if ready.site.engine().dialect.name != "postgresql":
        pytest.skip("只有 PostgreSQL 要转换")
    back_to_the_old_tables(ready)
    slip = ready.give().json()["receipt"]
    before = [ready.rows(t) for t in KEPT]
    ready.lab.kit.prepare()
    with ready.site.engine().connect() as c:
        off = set(c.exec_driver_sql("SELECT relname FROM pg_class WHERE relkind IN ('r', 'S') AND relpersistence = 'u' AND relname LIKE 'collect%%'").scalars())
    assert off == {"collect_seen", "collect_once"}
    assert [ready.rows(t) for t in KEPT] == before and ready.ask(slip).json() == {"state": "new"}


@pytest.mark.parametrize("path", [("collect_receipt", "collect_item"), ("collect_item", "collect_receipt"), ("collect_item", "collect_form")])
def test_upgrade_while_in_use(ready, path):
    """转换时有人正在查回执、看列表或标为完成：他们照常做完，转换等他们走了再做，不会互相卡住。"""
    if ready.site.engine().dialect.name != "postgresql":
        pytest.skip("只有 PostgreSQL 要转换")
    back_to_the_old_tables(ready)
    slip = ready.give().json()["receipt"]
    other = create_engine(ready.site.engine().url)
    with ThreadPoolExecutor(1) as pool, other.connect() as visitor, other.connect() as watch:
        visitor.exec_driver_sql(f"SELECT * FROM {path[0]}")
        job = pool.submit(ready.lab.kit.prepare)
        for _ in range(200):
            if watch.scalar(text("SELECT count(*) FROM pg_locks WHERE NOT granted AND relation IS NOT NULL")):
                break
            time.sleep(0.01)
        else:
            pytest.fail("转换没有在等，没测到要测的")
        visitor.exec_driver_sql(f"SELECT * FROM {path[1]} FOR UPDATE")
        visitor.rollback()
        job.result(30)
    other.dispose()
    with ready.site.engine().connect() as c:
        assert c.scalar(text("SELECT relpersistence FROM pg_class WHERE relname = 'collect_receipt'")) == "p"
    assert ready.ask(slip).json() == {"state": "new"} and ready.give(school="乙校").status_code == 201


@pytest.mark.parametrize("upgraded", [False, True])
def test_received_survives_a_crash(ready, upgraded):
    """回了“提交成功”的，数据库被强制终止后还在，也还能接着收。"""
    engine = ready.site.engine()
    if engine.dialect.name != "postgresql" or not os.environ.get("CI"):
        pytest.skip("会让整个 PostgreSQL 异常重启一次，只在自动检查里做")
    slips = []
    if upgraded:
        back_to_the_old_tables(ready)
        slips.append(ready.give(school="甲校").json()["receipt"])
        ready.lab.kit.prepare()
    slips += [ready.give(school=name).json()["receipt"] for name in ("乙校", "丙校")]
    before = [ready.rows(t) for t in KEPT]
    with pytest.raises(DBAPIError), engine.connect() as c:
        c.exec_driver_sql("COPY (SELECT 1) TO PROGRAM 'kill -9 $PPID'")
    engine.dispose()
    for _ in range(100):
        try:
            after = [ready.rows(t) for t in KEPT]
            break
        except DBAPIError:  # 正在恢复
            time.sleep(0.2)
    assert after == before and [ready.ask(s).json()["state"] for s in slips] == ["new"] * len(slips)
    assert ready.give(school="丁校").status_code == 201


@pytest.mark.parametrize(("have", "told"), [("0.2.11+eave", True), ("0.2.12+eave", False), ("0.3.0", False), (None, False)])
def test_old_backup_plugin_is_reported(ready, monkeypatch, have, told):
    def version(name):
        if have is None:
            raise service.PackageNotFoundError(name)
        return have

    monkeypatch.setattr(service, "version", version)
    with ready.site.session() as db:
        assert ("collect backup" in ready.plugin.checks(db)) is (told and db.get_bind().dialect.name == "postgresql")


def big(page: int, total: int) -> bytes:
    """编一份正好这么大的：page 是几个字符，total 是整份几个字节。"""
    row, n = "", 0
    while len(row) < page - 300:
        n = n % 999 + 1
        row += f'<tr><td class="c">课程{n}<br>教师{n}<br>1-16周(单)[01-02节]</td></tr>'
    text = f"<table>{row}</table>"
    text += " " * (page - len(text))
    raw = json.dumps(one(page=text), ensure_ascii=False, separators=(",", ":")).encode()
    assert len(text) == page and len(raw) <= total
    return raw[:-1] + b" " * (total - len(raw)) + b"}"


def test_right_at_the_limit(ready):
    master, most = ready.key(), 48 << 10
    han = json.dumps(one(page="课程1 " * 9000), ensure_ascii=False).encode()  # 字符没超，字节超了
    assert ready.give(raw=han, head=ready.head(master, han)).status_code == 413
    codes = []
    for page, total in ((30000, 65536), (30000, 65537)):
        raw = big(page, total)
        codes.append(ready.give(raw=raw, head=ready.head(master, raw)).status_code)
    assert codes == [201, 413]
    fits = [ready.give(master, page="<p>1</p>" * (most // 8) + tail) for tail in ("", "1")]
    assert [r.status_code for r in fits] == [201, 422] and fits[1].json()["field"] == "page"


def test_one_network_in_ipv6(ready):
    """IPv6 同一段 /64 里换地址，仍然算一个网络。"""
    ready.form(limits={"loose_each": 1, "loose_total": 9})
    got = []
    for n, ip in enumerate(("2001:db8:1:2::1", "2001:db8:1:2:ffff::9", "2001:db8:1:3::1", "203.0.113.9", "::ffff:203.0.113.9")):
        ready.site.client_ip = lambda request, ip=ip: ip
        got.append(ready.give(school=f"第{n}所").status_code)
    assert got == [201, 429, 201, 201, 429] and service.net_of("") == ""


def test_in_english(ready):
    """后台和软件收到的报错都跟着请求的语言走，不带就是站点的第一种。"""
    ready.site.languages = ("zh-CN", "en")
    en = {"accept-language": "en"}
    assert ready.give(head=en, school=" ").json() == {"detail": "At most 40 characters", "field": "school"}
    assert ready.give(school=" ").json()["detail"] == "最多 40 个字"
    assert ready.give(head=en, page="<td>张三</td>").json()["detail"] == "Contains unmasked text or unsupported symbols"
    twice = SCHOOL | {"fields": SCHOOL["fields"] * 2}
    assert "Duplicate field names" in ready.web.post("/collect/forms", json=twice, headers=en).text
    assert ready.web.get("/collect/items/99", headers=en).json()["detail"] == "The submission doesn't exist or was deleted"

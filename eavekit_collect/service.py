"""收、查、撤回、清理。除了定时任务，都不提交。"""

import hashlib
import hmac
import ipaddress
import json
import re
import secrets
from collections.abc import Mapping
from importlib.metadata import PackageNotFoundError, version
from typing import Any

from eavekit import Refuse, i18n
from sqlalchemy import delete, func, insert, select, update

from . import fields
from .store import body, form, item, key, once, receipt, seen, stop
from .text import T

DRIFT = 600  # 签名里的时间前后差多少秒以内
DAY = 24 * 3600 * 1000
AGAIN = 10  # 合并的不占份数，但一天最多是份数的几倍，免得拿同一份刷
SIGNED = re.compile(rf"({fields.BUILD.pattern});([0-9]{{1,12}});([0-9a-f]{{32}});([0-9a-f]{{64}})")  # 版本/平台;时间;随机数;签名
WRONG = T("wrong")
KEYS = 2
SKIPS = (0, 2, 12)  # 备份插件从这一版起，在 PostgreSQL 上也看表的说明跳过


def old_backup() -> str:
    """装着的备份插件太旧就返回它的版本，没装或者够新是空的。"""
    try:
        have = version("eavekit-backup").split("+")[0]
    except PackageNotFoundError:
        return ""
    return have if tuple(int(n) for n in re.findall(r"[0-9]+", have)[:3]) < SKIPS else ""


def sha(data: bytes | str) -> str:
    return hashlib.sha256(data.encode() if isinstance(data, str) else data).hexdigest()


def key_of(master: bytes, app: str, build: str) -> bytes:
    """一版一把。拆开安装包只拿得到这一版的，算不出别的。"""
    return hmac.new(master, f"{app}/{build}".encode(), "sha256").digest()


def head_of(master: bytes, app: str) -> str:
    """签名放在哪个请求头里。跟着总密钥走，公开的代码里看不到。"""
    return "X-" + hmac.new(master, f"{app}/header".encode(), "sha256").hexdigest()[:12]


def sign(master: bytes, app: str, name: str, build: str, at: str, nonce: str, raw: bytes) -> str:
    told = f"give1\n{app}/{name}\n{build}\n{at}\n{nonce}\n{sha(raw)}"
    return hmac.new(key_of(master, app, build), told.encode(), "sha256").hexdigest()


def net_of(ip: str) -> str:
    """一个网络算一份。IPv6 一家一户分到的是一整段 /64，按段算。认不出的照原样。"""
    try:
        at = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    if at.version == 4:
        return str(at)
    return str(at.ipv4_mapped or ipaddress.ip_network((int(at), 64), strict=False))


def once_only(pairs: list[tuple[str, Any]]) -> dict:
    """同一个键写两遍的不收：查的是一个，存的可能是另一个。"""
    if len({k for k, _ in pairs}) < len(pairs):
        raise ValueError("重了")  # i18n: 当场接住，不显示
    return dict(pairs)


def no_number(_: str) -> None:
    raise ValueError("不是数字")  # i18n: 当场接住，不显示


class Collect:
    def __init__(self, kit: Any) -> None:
        self.kit, self.host = kit, kit.host

    def time(self) -> int:
        return int(self.host.now().timestamp() * 1000)

    # ---------------- 定下收什么 ----------------

    def parts(self, row: Any) -> list[fields.Part]:
        return [fields.Part.model_validate(p) for p in row.fields]

    def form(self, db: Any, id: int, lock: bool = False) -> Any:
        ask = select(form).where(form.c.id == id)
        if (row := db.execute(ask.with_for_update() if lock else ask).first()) is None:
            raise Refuse(T("gone.form"), 404)
        return row

    def save(self, db: Any, new: dict) -> int:
        """按软件和名字找，有了就改。改了字段，以前收的照原样留着。新加的先关着。"""
        parts = [fields.Part.model_validate(p) for p in new["fields"]]
        label = next((p for p in parts if p.key == new["label"]), None)
        if label is None or label.kind not in ("text", "choice", "host") or not label.must:
            raise Refuse(T("label.kind"), 422)
        if not label.same:  # 不然第一个人撤回了，他写的字还当着这一条的名字
            raise Refuse(T("label.same"), 422)
        where = (form.c.app == new["app"], form.c.name == new["name"])
        if id := db.scalar(select(form.c.id).where(*where)):
            db.execute(update(form).where(form.c.id == id).values(**new))
            return id
        return db.execute(insert(form).values(**new, open=False)).inserted_primary_key[0]

    def switch(self, db: Any, id: int, open: bool) -> Any:
        row = self.form(db, id)
        db.execute(update(form).where(form.c.id == id).values(open=open))
        return row

    def remove(self, db: Any, id: int) -> Any:
        row = self.form(db, id, lock=True)
        for one in db.scalars(select(item.c.id).where(item.c.form == id)).all():
            self.drop(db, one)
        db.execute(delete(once).where(once.c.form == id))
        db.execute(delete(form).where(form.c.id == id))
        return row

    # ---------------- 密钥 ----------------

    def give_key(self, db: Any, app: str) -> str:
        """给一个软件发一把总密钥，全文只在这次返回。"""
        if db.scalar(select(func.count()).select_from(key).where(key.c.app == app)) >= KEYS:
            raise Refuse(T("keys.full"), 409)
        master = secrets.token_hex(32)
        db.execute(insert(key).values(app=app, secret=self.kit.service("vault").seal("collect.key", master), at=self.time()))
        return master

    def drop_key(self, db: Any, id: int) -> str:
        app = db.scalar(select(key.c.app).where(key.c.id == id))
        if app is None:
            raise Refuse(T("gone.key"), 404)
        db.execute(delete(key).where(key.c.id == id))
        return app

    def halt(self, db: Any, app: str, build: str, off: bool) -> None:
        where = (stop.c.app == app, stop.c.build == build)
        db.execute(delete(stop).where(*where))
        if off:
            db.execute(insert(stop).values(app=app, build=build))

    def _signed(self, db: Any, row: Any, heads: Mapping[str, str], raw: bytes) -> tuple[str, str]:
        """签名对了就返回版本和随机数，没带是两个空的，带了但不对就不收。"""
        vault, held = self.kit.service("vault"), []
        for secret in db.scalars(select(key.c.secret).where(key.c.app == row.app)):
            try:
                master = bytes.fromhex(vault.open("collect.key", secret))
            except ValueError:  # 主密钥换错了，或者是从别处恢复的。checks 会说
                continue
            if told := heads.get(head_of(master, row.app)):
                held.append((master, told))
        for master, told in held:
            if got := SIGNED.fullmatch(told):
                build, at, nonce, mark = got.groups()
                near = abs(int(at) - self.time() // 1000) <= DRIFT
                if near and hmac.compare_digest(sign(master, row.app, row.name, build, at, nonce, raw), mark):
                    if not db.scalar(select(stop.c.app).where(stop.c.app == row.app, stop.c.build == build)):
                        return build, nonce
        if held:
            raise Refuse(WRONG, 401)
        return "", ""

    # ---------------- 对外：收、问、撤回 ----------------

    def find(self, db: Any, app: str, name: str) -> Any:
        if (row := db.execute(select(form).where(form.c.app == app, form.c.name == name)).first()) is None:
            raise Refuse(T("gone.form"), 404)
        return row

    def used(self, db: Any) -> int:
        return db.scalar(select(func.coalesce(func.sum(body.c.size), 0)))

    def full(self, db: Any, row: Any) -> str:
        """为什么收不下了，空的是还能收。"""
        waiting = db.scalar(select(func.count()).select_from(item).where(item.c.form == row.id, item.c.done.is_(False)))
        if waiting >= row.limits["waiting"]:
            return T("full.waiting", n=waiting)
        if self.used(db) >= int(self.host.setting("collect_space")) << 20:
            return T("full.space")
        return ""

    def door(self, db: Any, app: str, name: str) -> dict:
        row = self.find(db, app, name)
        return {"open": row.open and not self.full(db, row), "version": 1, "max": row.limits["bytes"], "now": self.time() // 1000}

    def take(self, db: Any, app: str, name: str, raw: bytes, heads: Mapping[str, str], ip: str) -> str:
        """收一份，返回回执。先看签名和内容，都对了才占住这种收集来数份数。"""
        row = self.find(db, app, name)
        if not row.open:
            raise Refuse(T("closed"), 503)
        if len(raw) > row.limits["bytes"]:
            raise Refuse(T("big"), 413)
        build, nonce = self._signed(db, row, heads, raw)
        try:
            data = json.loads(raw.decode(), object_pairs_hook=once_only, parse_constant=no_number, parse_float=no_number)
        except (ValueError, RecursionError):
            raise Refuse(T("bad.format"), 422) from None
        parts = self.parts(row)
        fields.check(parts, data, build)
        neat = json.dumps(data, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        same = sha(json.dumps([bool(build), [data.get(p.key) for p in parts if p.same]], ensure_ascii=False, sort_keys=True))
        return self._keep(db, row.id, str(data[row.label]), same, neat, build, nonce, ip)

    def _keep(self, db: Any, id: int, label: str, same: str, neat: str, build: str, nonce: str, ip: str) -> str:
        row, now, sure = self.form(db, id, lock=True), self.time(), bool(build)  # 同一种排着队，数得准，也不会两个人各起一条
        if not row.open:
            raise Refuse(T("closed"), 503)
        if sure:
            if db.scalar(select(once.c.at).where(once.c.form == id, once.c.nonce == nonce)):
                raise Refuse(WRONG, 401)
            db.execute(insert(once).values(form=id, nonce=nonce, at=now))
        one = db.scalar(select(item.c.id).where(item.c.form == id, item.c.same == same))
        held = db.execute(select(body.c.id, body.c.hash).where(body.c.item == one)).all() if one else []
        twin = next((b.id for b in held if b.hash == sha(neat)), None)
        fresh = twin is None and len(held) < row.limits["samples"]
        if fresh and (why := self.full(db, row)):
            raise Refuse(T("full", why=why), 503)
        self._count(db, row, sure, fresh, ip)
        if one is None:
            one = db.execute(insert(item).values(form=id, same=same, label=label, sure=sure, done=False, note="", at=now)).inserted_primary_key[0]
        if fresh:
            twin = db.execute(insert(body).values(item=one, hash=sha(neat), data=neat, size=len(neat.encode()), build=build, at=now)).inserted_primary_key[0]
        slip = secrets.token_urlsafe(24)
        db.execute(insert(receipt).values(hash=sha(slip), item=one, body=twin, at=now))
        return slip

    def _count(self, db: Any, row: Any, sure: bool, fresh: bool, ip: str) -> None:
        """一个网络和一共各数一次。存了新内容的占份数，合并的另外数，宽十倍。"""
        day, times = self.host.now().date().isoformat(), 1 if fresh else AGAIN
        start = f"{row.id} {'sure' if sure else 'loose'} {'new' if fresh else 'same'} "
        who = self.kit.service("vault").tag("collect.from", f"{day} {net_of(ip)}")
        for name, most in ((sha(who), row.limits["each" if sure else "loose_each"]), ("all", row.limits["total" if sure else "loose_total"])):
            where = (seen.c.day == day, seen.c.who == start + name)
            had = db.scalar(select(seen.c.times).where(*where))
            if (had or 0) >= most * times:
                raise Refuse(T("tries"), 429)
            db.execute(update(seen).where(*where).values(times=had + 1) if had else insert(seen).values(day=day, who=start + name, times=1))

    def _slip(self, db: Any, app: str, name: str, slip: str) -> Any:
        ask = select(receipt.c.hash, receipt.c.item, receipt.c.body, item.c.form, item.c.done, item.c.note).join(item, item.c.id == receipt.c.item)
        return db.execute(ask.where(receipt.c.hash == sha(slip), item.c.form == self.find(db, app, name).id)).first()

    def state(self, db: Any, app: str, name: str, slip: str) -> dict:
        got = self._slip(db, app, name, slip)
        return {"state": "gone"} if got is None else {"state": "done", "note": got.note} if got.done else {"state": "new"}

    def withdraw(self, db: Any, app: str, name: str, slip: str) -> None:
        """撤回。内容只有他一个人交过的马上删，没有这张回执也当成撤好了。"""
        self.form(db, self.find(db, app, name).id, lock=True)
        if got := self._slip(db, app, name, slip):
            self._forget(db, [got.hash])

    def _forget(self, db: Any, hashes: list[str]) -> None:
        """去掉几张回执，再去掉没人指着的内容和条目。"""
        rows = db.execute(select(receipt.c.item, receipt.c.body).where(receipt.c.hash.in_(hashes))).all()
        db.execute(delete(receipt).where(receipt.c.hash.in_(hashes)))
        for column, table in ((receipt.c.body, body), (receipt.c.item, item)):
            was = {getattr(r, column.name) for r in rows} - {None}
            held = {*db.scalars(select(column).where(column.in_(was)))}
            db.execute(delete(table).where(table.c.id.in_(was - held)))

    # ---------------- 后台 ----------------

    def look(self, db: Any) -> dict:
        count = {(f, d): n for f, d, n in db.execute(select(item.c.form, item.c.done, func.count()).group_by(item.c.form, item.c.done))}
        rows = db.execute(select(form).order_by(form.c.app, form.c.id)).all()
        return {
            "url": self.host.setting("collect_url").rstrip("/"), "used": self.used(db), "space": int(self.host.setting("collect_space")) << 20,
            "forms": [{**r._mapping, "fresh": count.get((r.id, False), 0), "done": count.get((r.id, True), 0), "full": i18n.local(self.full(db, r))} for r in rows],
            "keys": [{"id": k.id, "app": k.app, "at": k.at} for k in db.execute(select(key).order_by(key.c.id))],
            "stops": [{"app": s.app, "build": s.build} for s in db.execute(select(stop).order_by(stop.c.app, stop.c.build))],
        }

    def items(self, db: Any, id: int, after: int, most: int = 50) -> dict:
        """没处理的在前，新的在前。after 是跳过前几条。"""
        self.form(db, id)
        rows = db.execute(select(item).where(item.c.form == id).order_by(item.c.done, item.c.id.desc()).offset(after).limit(most + 1)).all()
        people = dict(db.execute(select(receipt.c.item, func.count()).where(receipt.c.item.in_([r.id for r in rows])).group_by(receipt.c.item)).all())
        out = [{"id": r.id, "label": r.label, "sure": r.sure, "done": r.done, "note": r.note, "at": r.at, "people": people.get(r.id, 0)} for r in rows[:most]]
        return {"rows": out, "more": len(rows) > most}

    def one(self, db: Any, id: int) -> dict:
        if (row := db.execute(select(item).where(item.c.id == id)).first()) is None:
            raise Refuse(T("gone.item"), 404)
        people = db.scalar(select(func.count()).select_from(receipt).where(receipt.c.item == id))
        held = db.execute(select(body).where(body.c.item == id).order_by(body.c.id)).all()
        return {"id": id, "form": row.form, "label": row.label, "sure": row.sure, "done": row.done, "note": row.note, "at": row.at, "people": people,
                "bodies": [{"id": b.id, "data": json.loads(b.data), "size": b.size, "build": b.build, "at": b.at} for b in held]}

    def finish(self, db: Any, id: int, note: str) -> str:
        """做好了：内容马上删，留着名字和做在哪一版，交的人拿回执问得到。"""
        row = self.one(db, id)
        self.form(db, row["form"], lock=True)
        db.execute(update(receipt).where(receipt.c.item == id).values(body=None))
        db.execute(delete(body).where(body.c.item == id))
        db.execute(update(item).where(item.c.id == id).values(done=True, note=note, same=None))
        return row["label"]

    def drop(self, db: Any, id: int) -> str:
        row = self.one(db, id)
        self.form(db, row["form"], lock=True)
        for table in (receipt, body):
            db.execute(delete(table).where(table.c.item == id))
        db.execute(delete(item).where(item.c.id == id))
        return row["label"]

    def sweep(self, db: Any) -> None:
        """到期的删掉，一种一种来，各自提交。"""
        now = self.time()
        db.execute(delete(once).where(once.c.at < now - 3 * DRIFT * 1000))
        db.execute(delete(seen).where(seen.c.day < self.host.now().date().isoformat()))
        db.commit()
        for id in db.scalars(select(form.c.id)).all():
            row = db.execute(select(form).where(form.c.id == id).with_for_update()).first()
            while row:
                mine = select(receipt.c.hash).join(item, item.c.id == receipt.c.item).where(item.c.form == id)
                old = db.scalars(mine.where(receipt.c.at < now - row.limits["days"] * DAY).limit(200)).all()
                if not old:
                    break
                self._forget(db, old)
            db.commit()

    def checks(self, db: Any) -> dict[str, str]:
        rows = db.execute(select(form).where(form.c.open)).all()
        bad = {f"collect {r.app}/{r.name}": T("warn.full", app=r.app, title=r.title, why=why) for r in rows if (why := self.full(db, r))}
        for k in db.execute(select(key)):
            try:
                self.kit.service("vault").open("collect.key", k.secret)
            except ValueError:
                bad[f"collect key {k.id}"] = T("warn.key", app=k.app)
        if db.get_bind().dialect.name == "postgresql" and (have := old_backup()):
            bad["collect backup"] = T("warn.backup", have=have, want=".".join(map(str, SKIPS)))
        return bad

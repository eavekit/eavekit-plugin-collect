"""收集。能收哪些字段在 fields.py，网页结构怎么查在 shape.py，表在 store.py，收、撤回和清理在 service.py。"""

from eavekit import Migration, Permission, Plugin, Setting, Task, i18n, public
from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import service, store
from .fields import BUILD, KEY, Bad, Part, apart
from .text import T

SLUG = r"^[a-z0-9][a-z0-9-]{0,39}$"
BIGGEST = 64 << 10


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Limits(Strict):
    """each 是一个网络一天几份，total 是一共一天几份，前面带 loose 的是没核对来源的。samples 是一条里最多留几份不一样的。"""

    bytes: int = Field(BIGGEST, ge=1024, le=BIGGEST)
    each: int = Field(200, ge=1, le=100_000)
    total: int = Field(2000, ge=1, le=100_000)
    loose_each: int = Field(10, ge=0, le=100_000)
    loose_total: int = Field(50, ge=0, le=100_000)
    waiting: int = Field(2000, ge=1, le=20_000)
    samples: int = Field(3, ge=1, le=20)
    days: int = Field(180, ge=1, le=365)


class Form(Strict):
    app: str = Field(pattern=SLUG)
    name: str = Field(pattern=SLUG)
    title: str = Field(min_length=1, max_length=40)
    fields: list[Part] = Field(min_length=1, max_length=40)
    label: str = Field(pattern=KEY)
    limits: Limits = Limits()

    @model_validator(mode="after")
    def fits(self):
        apart([p.key for p in self.fields])
        return self


class Switch(Strict):
    open: bool


class Done(Strict):
    note: str = Field("", max_length=80)


class App(Strict):
    app: str = Field(pattern=SLUG)


class Stop(Strict):
    app: str = Field(pattern=SLUG)
    build: str = Field(pattern=rf"^{BUILD.pattern}$")
    off: bool


class Slip(Strict):
    receipt: str = Field(min_length=1, max_length=100)


async def raw(request: Request) -> bytes:
    """原样的请求体，签名要按它算。一超过就不再读，service.take 会说太大。"""
    got = b""
    async for more in request.stream():
        got += more
        if len(got) > BIGGEST:
            break
    return got


class Collect(Plugin):
    name = "collect"
    title = "收集"
    tags = ("网站", "工具")
    protocol = "0.1"
    version = "0.1.3"
    project = "eavekit/eavekit-plugin-collect"
    needs = ("vault", "step_up")
    uses = ("people",)
    sealed = (("collect_key", "secret", "collect.key"),)
    metadata = store.meta
    migrations = (Migration("keep_out_of_backups", store.keep_out_of_backups, new_site=True), Migration("survive_a_crash", store.survive_a_crash))
    permissions = (
        Permission("collect:read", T("perm.read"), T("plugin.title")),
        Permission("collect:manage", T("perm.manage"), T("plugin.title")),
    )
    settings = (
        Setting("collect_url", T("set.url"), "", T("set.url.help")),
        Setting("collect_space", T("set.space"), 512, T("set.space.help"), unit="MB", least=1, most=10240),
    )
    tasks = (Task("删除到期的收集内容", "sweep", 60, title=T("task.sweep")),)
    slots = {"monitor.checks": "checks"}

    def setup(self, kit):
        self.kit, self.collect = kit, service.Collect(kit)

    def sweep(self, db):
        self.collect.sweep(db)

    def checks(self, db):
        return self.collect.checks(db)

    def tell(self, db, title):
        host = self.kit.host
        if "people" in host.capabilities:
            host.notify(db, host.who_can(db, "collect:manage"), "collect.key", title, T("note.check"), host.page("/collect"))

    def routers(self):
        host, it, api = self.kit.host, self.collect, APIRouter(prefix="/collect")
        read, manage = lambda: host.user("collect:read"), lambda: host.user("collect:manage")

        @api.get("")
        def look(me=read(), db=host.db()):
            """有哪几种收集，各有多少，有哪些密钥"""
            return it.look(db)

        @api.post("/forms")
        def save(body: Form, request: Request, me=manage(), db=host.db()):
            """加一种收集，已经有的就换字段和限制。新加的先关着"""
            host.step_up(db, request, me, T("step.save"))
            it.save(db, body.model_dump())
            host.audit(db, me, "collect.form", f"{body.app}/{body.name}", body.title)
            db.commit()
            return it.look(db)

        @api.post("/forms/{id}/switch")
        def switch(id: int, body: Switch, me=manage(), db=host.db()):
            """对外收不收"""
            row = it.switch(db, id, body.open)
            host.audit(db, me, "collect.open" if body.open else "collect.close", f"{row.app}/{row.name}")
            db.commit()
            return it.look(db)

        @api.post("/forms/{id}/remove")
        def remove(id: int, request: Request, me=manage(), db=host.db()):
            """删掉一种收集和收来的全部内容"""
            host.step_up(db, request, me, T("step.remove"))
            row = it.remove(db, id)
            host.audit(db, me, "collect.remove", f"{row.app}/{row.name}")
            db.commit()
            return it.look(db)

        @api.get("/forms/{id}/items")
        def items(id: int, after: int = Query(0, ge=0, le=100_000), me=read(), db=host.db()):
            """收来的，没处理的在前。after 是跳过前几条"""
            return it.items(db, id, after)

        @api.get("/items/{id}")
        def one(id: int, me=read(), db=host.db()):
            """一条里留着的内容"""
            return it.one(db, id)

        @api.post("/items/{id}/done")
        def done(id: int, body: Done, me=manage(), db=host.db()):
            """做好了，内容马上删，只留名字和做在哪一版"""
            it.finish(db, id, body.note.strip())
            host.audit(db, me, "collect.done", str(id), body.note.strip())
            db.commit()
            return {"ok": True}

        @api.post("/items/{id}/remove")
        def drop(id: int, me=manage(), db=host.db()):
            """删掉一条，交的人再来问就说没有了"""
            it.drop(db, id)
            host.audit(db, me, "collect.drop", str(id))
            db.commit()
            return {"ok": True}

        @api.post("/keys")
        def give(body: App, request: Request, me=manage(), db=host.db()):
            """给一个软件发一把总密钥，全文只在这次返回"""
            host.step_up(db, request, me, T("step.key"))
            key = it.give_key(db, body.app)
            host.audit(db, me, "collect.key", body.app)
            self.tell(db, T("note.key", app=body.app))
            db.commit()
            return {"key": key}

        @api.post("/keys/{id}/remove")
        def take_back(id: int, request: Request, me=manage(), db=host.db()):
            """作废一把总密钥，用它打的包以后按没核对来源算"""
            host.step_up(db, request, me, T("step.key.off"))
            host.audit(db, me, "collect.key_off", it.drop_key(db, id))
            db.commit()
            return it.look(db)

        @api.post("/stops")
        def halt(body: Stop, me=manage(), db=host.db()):
            """停掉一版的密钥，或者放回来"""
            it.halt(db, body.app, body.build, body.off)
            host.audit(db, me, "collect.stop" if body.off else "collect.unstop", f"{body.app}/{body.build}")
            db.commit()
            return it.look(db)

        door = APIRouter(prefix="/collect/give/{app}/{name}", dependencies=[public("软件的用户自愿交内容，不用登录；开关、签名、字段和份数在 service.take 里核对")])

        @door.get("")
        def ask(app: str, name: str, db=host.db()):
            """现在收不收，一份最大多少。now 是服务器的秒数，签名用它"""
            return it.door(db, app, name)

        @door.post("", status_code=201)
        def take(app: str, name: str, request: Request, data: bytes = Depends(raw), db=host.db()):
            """交一份，返回回执。字段不合格的整份不收，回 422 说是哪个字段"""
            try:
                slip = it.take(db, app, name, data, request.headers, host.client_ip(request))
            except Bad as e:
                return JSONResponse({"detail": i18n.local(e.why), "field": e.field}, 422)
            db.commit()
            return {"receipt": slip}

        @door.post("/state")
        def state(app: str, name: str, body: Slip, db=host.db()):
            """凭回执问做好了没有"""
            return it.state(db, app, name, body.receipt)

        @door.post("/withdraw", status_code=204)
        def withdraw(app: str, name: str, body: Slip, db=host.db()):
            """凭回执撤回。再撤一次也一样"""
            it.withdraw(db, app, name, body.receipt)
            db.commit()
            return Response(status_code=204)

        return [api, door]

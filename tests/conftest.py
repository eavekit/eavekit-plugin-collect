import base64
import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from eavekit import testing

from eavekit_collect import Collect, service

SCHOOL = json.loads((Path(__file__).parent.parent / "examples/school.json").read_text("utf-8"))
PAGE = '<table id="kb"><tr><th>节次</th><th>星期一</th></tr><tr><td>1<br>08:00</td><td rowspan="2">课程1<hr>第1-2节{第1-16周|单周}<br>教师1&nbsp;教室1</td></tr></table>'


def one(**more):
    """一份合格的内容。"""
    return {"version": 1, "school": "某某大学", "host": "https://jw.example.edu.cn", "system": "jwglxt", "by": "auto", "mapping": None,
            "page": PAGE, "app": {"version": "0.17.0", "platform": "windows"}} | more


class Vault:
    def tag(self, use, text):
        return hashlib.sha256(f"secret {use} {text}".encode()).hexdigest()

    def seal(self, use, text):
        return base64.b64encode(f"{use}|{text}".encode()).decode()

    def open(self, use, text):
        was, _, inside = base64.b64decode(text).decode().partition("|")
        if was != use:
            raise ValueError(use)
        return inside


class World:
    """站点、站长和一个软件。"""

    door = "/collect/give/dawn-tick/school"

    def __init__(self, lab):
        self.lab, self.site, self.plugin = lab, lab.site, lab.kit.plugins[0]
        self.web, self.out, self.turn = lab.client("collect:read collect:manage"), lab.client(), 0

    def look(self):
        return self.web.get("/collect").json()

    def form(self, **more):
        got = self.web.post("/collect/forms", json=SCHOOL | more)
        assert got.status_code == 200, got.text
        return got.json()["forms"][0]["id"]

    def key(self):
        return bytes.fromhex(self.web.post("/collect/keys", json={"app": "dawn-tick"}).json()["key"])

    def head(self, master, raw, build="0.17.0/windows", at=None, nonce=None):
        self.turn += 1
        at, nonce = str(at or int(self.site.clock.timestamp())), nonce or f"{self.turn:032x}"
        return {service.head_of(master, "dawn-tick"): ";".join((build, at, nonce, service.sign(master, "dawn-tick", "school", build, at, nonce, raw)))}

    def give(self, master=None, head=None, raw=None, **more):
        """交一份。master 写了就签名。"""
        raw = raw or json.dumps(one(**more), ensure_ascii=False).encode()
        head = head or (self.head(master, raw) if master else {})
        return self.out.post(self.door, content=raw, headers={"content-type": "application/json", **head})

    def ask(self, slip, what="state"):
        return self.out.post(f"{self.door}/{what}", json={"receipt": slip})

    def items(self):
        return self.web.get(f"/collect/forms/{self.look()['forms'][0]['id']}/items").json()["rows"]

    def later(self, **more):
        self.site.clock += timedelta(**more)
        with self.site.session() as db:
            self.plugin.sweep(db)

    def rows(self, table):
        with self.site.session() as db:
            return db.execute(table.select()).all()


@pytest.fixture
def world(tmp_path):
    site = testing.Site(tmp_path, ("step_up", "people"))
    site.clock = datetime(2026, 12, 26, 5, tzinfo=UTC)
    site.grants = {1: {"collect:manage"}}
    site.stored = {"collect_url": "https://www.example.com/give", "collect_space": 512}
    with testing.lab(tmp_path, Collect(), provide={"vault": Vault()}, site=site) as lab:
        yield World(lab)


@pytest.fixture
def ready(world):
    """已经有一种收集，开着。"""
    world.web.post(f"/collect/forms/{world.form()}/switch", json={"open": True})
    return world

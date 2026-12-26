from sqlalchemy import JSON, BigInteger, Boolean, Column, Integer, MetaData, String, Table, Text, UniqueConstraint, delete, text

meta = MetaData()
# 一种收集：哪个软件的，收哪些字段，一份多大，留几天，一天几份
form = Table(
    "collect_form", meta,
    Column("id", Integer, primary_key=True),
    Column("app", String(40), nullable=False), Column("name", String(40), nullable=False),
    Column("title", String(40), nullable=False),
    Column("fields", JSON, nullable=False),  # 见 fields.py 的 Field
    Column("label", String(40), nullable=False),  # 列表里拿哪个字段当名字
    Column("limits", JSON, nullable=False),  # 见 __init__.py 的 Limits
    Column("open", Boolean, nullable=False),
    UniqueConstraint("app", "name"),
)
# 打包用的总密钥，封着。一个软件最多两把，换的时候新旧同时能用
key = Table(
    "collect_key", meta,
    Column("id", Integer, primary_key=True), Column("app", String(40), nullable=False),
    Column("secret", Text, nullable=False), Column("at", BigInteger, nullable=False),
)
# 停用的版本，写成「0.17.0/windows」
stop = Table("collect_stop", meta, Column("app", String(40), primary_key=True), Column("build", String(64), primary_key=True))

ASIDE = "不进备份"  # 交的人撤回了、到期了，就真的没了
# 一条：几个人交了一样的，合成一条
item = Table(
    "collect_item", meta,
    Column("id", Integer, primary_key=True),
    Column("form", Integer, nullable=False, index=True),
    Column("same", String(64)),  # 要一样的那几个字段的摘要。做好以后是空的，以后再有人交就另起一条
    Column("label", String(200), nullable=False),
    Column("sure", Boolean, nullable=False),  # 来源核对过没有
    Column("done", Boolean, nullable=False), Column("note", String(80), nullable=False),  # 做在哪一版里
    Column("at", BigInteger, nullable=False),
    UniqueConstraint("form", "same"),
    comment=ASIDE, sqlite_autoincrement=True,  # 删掉的编号不再给下一条用，免得开着旧页面删错
)
# 一条里留着的内容，最多几份不一样的
body = Table(
    "collect_body", meta,
    Column("id", Integer, primary_key=True), Column("item", Integer, nullable=False, index=True),
    Column("hash", String(64), nullable=False), Column("data", Text, nullable=False), Column("size", Integer, nullable=False),
    Column("build", String(64), nullable=False), Column("at", BigInteger, nullable=False),
    comment=ASIDE,
)
# 回执，一人一张，只存哈希。body 空着是内容和别人合并了，没有另存
receipt = Table(
    "collect_receipt", meta,
    Column("hash", String(64), primary_key=True), Column("item", Integer, nullable=False, index=True),
    Column("body", Integer, index=True), Column("at", BigInteger, nullable=False, index=True),
    comment=ASIDE,
)
# 今天谁交了几份。谁是带密钥的摘要，第二天就删
seen = Table("collect_seen", meta,
    Column("day", String(10), primary_key=True), Column("who", String(120), primary_key=True), Column("times", Integer, nullable=False),
    comment=ASIDE,
)
# 用过的随机数，过了时间就删
once = Table("collect_once", meta,
    Column("form", Integer, primary_key=True), Column("nonce", String(32), primary_key=True), Column("at", BigInteger, nullable=False),
    comment=ASIDE,
)


def keep_out_of_backups(db) -> None:
    """备份带上了，撤回和到期就不算数。PostgreSQL 要另外改，别的看表的说明。"""
    if db.get_bind().dialect.name == "postgresql":
        for table in (item, body, receipt, seen, once):
            db.execute(delete(table))
            db.execute(text(f"ALTER TABLE {table.name} SET UNLOGGED"))

"""遮过文字的网页结构。交的一方先遮好，这里照同一份规矩再查一遍，多一个字都不收。

写法管得很死：小写的标签，属性带双引号，没有注释和脚本。浏览器的 outerHTML 就是这样写的。"""

import html
import re

from .text import T

TAGS = frozenset("table thead tbody tfoot tr th td caption colgroup col div span p br hr ul li".split())
ATTRS = frozenset(("id", "class", "rowspan", "colspan"))
TAG = re.compile(r'<(/?)([a-z][a-z0-9]{0,9})((?: [a-z]{1,10}="[^"<>&]{0,200}")*) ?/?>')
ATTR = re.compile(r' ([a-z]{1,10})="([^"<>&]{0,200})"')
NAME = re.compile(r"[A-Za-z0-9_\-:. ]*")
LONG = re.compile(r"[0-9]{5}")

HAN = re.compile("[\u3400-\u9fff]+")  # i18n: 认网页里的中文
NUM = "[一二三四五六七八九十]{1,3}"  # i18n: 认网页里的中文
# 连着的一串汉字，整串写成这样才留：星期几、上午下午、第几节、单双周。
# 按整串认，不按单个字认：不然“周小双”这样的人名也留下来了
DAY = "(?:星期[一二三四五六日天]|周[一二三四五六日天])?(?:上午|下午|晚上)?"  # i18n: 认网页里的中文
TIMES = re.compile(rf"{DAY}(?:第|第?{NUM}[大小]?节|[大小]?节|[单双]?周)?|{NUM}|[单双]|星期|节次|时间")  # i18n: 认网页里的中文
PAIRS = re.compile(r"(?<![0-9])(?:0[1-9]|1[0-9]){2,4}(?=[\])]?节)")  # i18n: 认网页里的中文。“0102节”，是第 1、2 节

ESCAPE = re.compile("&(?!(?:nbsp|amp|lt|gt);)")  # 浏览器只会写出这四种，别的能把编号藏进来
# 遮完只许剩这些。一个个列出来，不按“是不是符号”认：部首字“⽅”、圈起来的字母也算符号，看着却是字
SIGNS = frozenset(
    " \t\n\r\u00a0\u3000!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"
    "！＂＃＄％＆＇（）＊＋，－．／：；＜＝＞？＠［＼］＾＿｀｛｜｝～￥"
    "、。〈〉《》「」『』【】〔〕〖〗〜·・•…‘’“”‐‑‒–—―−×∶※→←↑↓√●○◎◆◇■□▲△▼▽★☆"
)


class Bad(ValueError):
    pass


def _text(raw: str, masks: re.Pattern, keep: frozenset[str], times: bool) -> None:
    """一段文字，也就是两个标签中间的那些。"""
    if ESCAPE.search(raw):
        raise Bad(T("shape.escape"))
    text = html.unescape(raw)
    if text.strip() in keep:
        return
    left = masks.sub(" ", text)
    if times:
        left = PAIRS.sub(" ", left)
        if re.search("[0-9]{3}", left):
            raise Bad(T("shape.digits"))
        left = HAN.sub(lambda run: " " if TIMES.fullmatch(run[0]) else run[0], re.sub("[0-9]", " ", left))
    if not SIGNS.issuperset(left):
        raise Bad(T("shape.text"))


def check(text: str, names: list[str], keep: list[str], times: bool) -> None:
    """names 是编号前面的名字，例如「课程」，后面最多三位数。keep 是整段照留的词。times 是星期、节次、周次和两位以内的数字照留。"""
    masks = re.compile(rf"(?:{'|'.join(re.escape(n) for n in names)})[0-9]{{1,3}}(?![0-9])") if names else re.compile(r"(?!)")
    words, at = frozenset(keep), 0
    for tag in TAG.finditer(text):
        _between(text[at:tag.start()], masks, words, times)
        at = tag.end()
        if tag[2] not in TAGS or tag[1] and tag[3]:
            raise Bad(T("shape.tag", tag=tag[2]))
        for name, value in ATTR.findall(tag[3]):
            if name not in ATTRS:
                raise Bad(T("shape.attr", name=name))
            if not NAME.fullmatch(value) or LONG.search(value) or name.endswith("span") and not re.fullmatch("[0-9]{1,3}", value):
                raise Bad(T("shape.value", name=name))
    _between(text[at:], masks, words, times)


def _between(raw: str, masks: re.Pattern, keep: frozenset[str], times: bool) -> None:
    if "<" in raw or ">" in raw:
        raise Bad(T("shape.broken"))
    if raw:
        _text(raw, masks, keep, times)

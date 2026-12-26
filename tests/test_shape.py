import pytest

from eavekit_collect import shape


def fine(text):
    try:
        shape.check(text, ["课程", "教师", "教室", "文字"], [], True)
    except shape.Bad:
        return False
    return True


@pytest.mark.parametrize("text", [
    "星期一(09-01)", "周二第1,2节{第1-16周}", "1\n08:00", "第一大节", "第1-2节", "[01-02-03-04]节", "[0102]节", "1-16周(单)", "{第1-16周|单周}", "一", "十二",
    "上午第一节", "课程12 教师3@教室1", "1-8,10-16周", "&nbsp;", "节次/星期", "周一", "-----", "（单）", "&lt;1&gt;", "{第1-16周｜双周}", "1~8周", "第1～8周",
    "★ 周一 ※", "●", "《》【】、。“”—…", "1&amp;2", "\u3000 \n", "1节 文字1", "0102节 文字1", "1节文字1",
])
def test_times_stay(text):
    assert fine(f"<td>{text}</td>")


@pytest.mark.parametrize("text", [
    "周小双", "周大一", "周双", "周一帆", "周三一", "单周敏", "张三", "高等数学", "教三-201", "2026", "20240101001", "课程1234", "课程A", "abc", "１２３", "013812345678节",
    "&#24352;", "&#x5f20;&#x4e09;", "张\u200b三", "\u202e", "课程1张",
    "⽅⽂", "⻩", "ⓏⓌ", "🅰🅱", "㈱㊙", "⠓⠊", "①②", "〇", "\u2003", "😀", "&#20240101123456;", "&#42;", "&#x2a;", "&copy;", "&", "&nbsp", "&amp;#2024;",
    "1节A李四", "2节20260001", "0102节王五", "[0102]节王五", "0102节20260001", "0102节2026", "第一节王五", "第1-2节A",
    "1节 李四", "1节&nbsp;A101", "1节李四", "1节(李四)", "1-2节/教三",
])
def test_words_do_not(text):
    assert not fine(f"<td>{text}</td>") and not fine(text)


@pytest.mark.parametrize("text", [
    "<script>1</script>", "<img>", '<td title="1">1</td>', '<td id="20240101">1</td>', '<td id="张三">1</td>', '<td rowspan="a">1</td>', "<td onclick=1>1</td>", "<!-- 张三 -->",
    "<td", "<TD>1</TD>", "<td id='a'>1</td>", '<a href="x">1</a>', "1 > 2", '<td id="a&amp;b">', '</td id="a">',
])
def test_other_markup_is_refused(text):
    assert not fine(text)


def test_big_and_odd_is_quick():
    """一份最大 48 KB，挑最难认的写法也不会卡住。"""
    for text in ("<td " * 12000, "<td" + ' id="a"' * 7000, "一" * 16000, "课程" * 8000, "01" * 24000, "&" * 48000):
        fine(text)

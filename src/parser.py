"""规则解析器：不依赖大模型，从中文自然语言里抽取任务字段。

设计目标：作为 AI 功能不可用或输出不合法时的兜底路径。宁可抽不全，
也不能让核心功能失效；同时不让“清洗标题”误删正文里有意义的字。
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Dict, Optional, Tuple

from .models import MAX_COURSE_LEN, MAX_TITLE_LEN, ValidationError

WEEKDAY_CN = {
    "一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6,
}
# 顺序很重要：必须先匹配更长的“大后天”，否则会被“后天”抢先命中。
RELATIVE_DAYS = (
    ("大后天", 3), ("今天", 0), ("今日", 0),
    ("明天", 1), ("明日", 1), ("后天", 2),
)
PRIORITY_HIGH = ("高优先级", "重要", "紧急", "必交", "加急", "很急", "尽快", "ddl")
PRIORITY_LOW = ("低优先级", "可选", "有空", "选做")
NEGATED_HIGH = ("不重要", "不着急", "不急")
MAX_RELATIVE_DAYS = 36500


def _weekday_date(today: date, target_cn: str, prefix: Optional[str]) -> date:
    """按“周几 / 本周几 / 下周几 / 下下周几”计算日期。"""
    target = WEEKDAY_CN[target_cn]
    monday = today - timedelta(days=today.weekday())
    if prefix in ("本", "这"):
        return monday + timedelta(days=target)
    if prefix == "下":
        return monday + timedelta(days=7 + target)
    if prefix == "下下":
        return monday + timedelta(days=14 + target)
    # 不带前缀：取即将到来的那个周几，今天正好是周几时取今天。
    return today + timedelta(days=(target - today.weekday()) % 7)


def _checked_date_delta(today: date, days: int) -> date:
    if days > MAX_RELATIVE_DAYS:
        raise ValidationError("相对日期超过 100 年，无法处理")
    return today + timedelta(days=days)


def parse_due_date(text: str, today: Optional[date] = None) -> Tuple[Optional[date], str]:
    """从文本中抽取截止日期，返回 (日期, 命中的片段)。未命中返回 (None, '')。"""
    today = today or date.today()

    # 1a. 完整日期：2026-12-20 / 2026/12/20 / 2026年12月20日
    m = re.search(
        r"(?<!\d)(\d{4})\s*[-/年]\s*(\d{1,2})\s*[-/月]\s*(\d{1,2})(?:\s*[日号])?(?!\d)",
        text,
    )
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3))), m.group(0)
        except ValueError:
            return None, ""

    # 1b. 省略年份：12月20日 / 12/20。按当年处理，已过去的日期照实记录。
    m = re.search(
        r"(?<![\d年])(\d{1,2})\s*[月/-]\s*(\d{1,2})(?:\s*[日号])?(?!\d)",
        text,
    )
    if m:
        try:
            return date(today.year, int(m.group(1)), int(m.group(2))), m.group(0)
        except ValueError:
            return None, ""

    # 2. 相对日期：先长后短，避免“大后天”被“后天”抢先。
    for word, offset in RELATIVE_DAYS:
        if word in text:
            return today + timedelta(days=offset), word

    # 3. N 天后 / N 周后（只接受阿拉伯数字）
    m = re.search(r"(\d+)\s*天后", text)
    if m:
        return _checked_date_delta(today, int(m.group(1))), m.group(0)
    m = re.search(r"(\d+)\s*周后", text)
    if m:
        return _checked_date_delta(today, int(m.group(1)) * 7), m.group(0)

    # 4. 下周三 / 本周五 / 周五 / 星期天
    m = re.search(r"(下{1,2}|本|这)?\s*(?:周|星期)\s*([一二三四五六日天])", text)
    if m:
        prefix, weekday = m.group(1), m.group(2)
        return _weekday_date(today, weekday, prefix), m.group(0)

    # 5. 月底 / 月末
    if "月底" in text or "月末" in text:
        if today.month == 12:
            return date(today.year, 12, 31), "月底"
        return date(today.year, today.month + 1, 1) - timedelta(days=1), "月底"

    return None, ""


def parse_priority(text: str) -> str:
    """抽取优先级；先移除“不急/不重要”等否定词，避免“急”字误判。"""
    lowered = text.lower()
    is_low = any(k in lowered for k in PRIORITY_LOW + NEGATED_HIGH)
    without_negation = lowered
    for word in NEGATED_HIGH:
        without_negation = without_negation.replace(word, "")
    if any(k in without_negation for k in PRIORITY_HIGH):
        return "high"
    if is_low:
        return "low"
    return "normal"


def parse_course(text: str) -> str:
    """抽取课程/标签，支持 #标签 与 【课程】两种写法。"""
    m = re.search(
        r"[#＃]\s*([^\s#，,。:：;；]{1,%d})" % MAX_COURSE_LEN,
        text,
    )
    if m:
        return m.group(1)
    m = re.search(r"【([^】]{1,%d})】" % MAX_COURSE_LEN, text)
    if m:
        return m.group(1)
    return ""


def parse_title(text: str, date_fragment: str = "") -> str:
    """去掉日期、标签和优先级词，得到简洁标题；兜底为原文前 120 字。"""
    title = text
    if date_fragment:
        title = title.replace(date_fragment, " ")

    # 与 parse_course 使用同一边界：冒号也是标签的结束符。
    title = re.sub(
        r"[#＃]\s*[^\s#，,。:：;；]{1,%d}" % MAX_COURSE_LEN,
        " ",
        title,
    )
    title = re.sub(r"【[^】]{1,%d}】" % MAX_COURSE_LEN, " ", title)

    # 日期被删掉后，紧跟着的“前 / 之前 / 以前”是截止助词，不是正文。
    title = re.sub(r"^\s*(?:之前|以前|前)\s*", " ", title)
    title = re.sub(r"(?<=\s)(?:之前|以前|前)(?=\s*[^\s])", " ", title)

    noise = sorted(
        [
            "高优先级", "低优先级", "不着急", "不重要", "提醒我", "大后天",
            "记得", "今天", "今日", "明天", "明日", "后天", "上午", "中午",
            "下午", "晚上", "早上", "今晚", "明晚", "重要", "紧急", "必交",
            "加急", "很急", "尽快", "可选", "选做", "有空", "不急", "ddl",
            "DDL",
        ],
        key=len,
        reverse=True,
    )
    for word in noise:
        title = title.replace(word, " ")

    # 只删除带数字的时间表达，绝不全局删除“点 / 分 / 交”这样的正文常用字。
    title = re.sub(r"\d{1,2}\s*(?:点|时)(?:\s*\d{1,2}\s*分)?", " ", title)
    title = re.sub(r"\d+\s*(?:天后|周后)", " ", title)
    title = re.sub(r"[:：，,。.、；;！!？?]+", " ", title)
    title = " ".join(title.split())

    changed = True
    while changed:
        changed = False
        for word in ("提醒我", "记得", "请在", "请", "需要"):
            if title.startswith(word):
                title = title[len(word):].lstrip()
                changed = True
    title = re.sub(r"^(?:提交|上交|完成|截止)\s*", "", title)
    title = re.sub(r"^(?:之前|以前|前)\s*", "", title)
    title = re.sub(r"^的\s*", "", title)
    title = re.sub(r"\s*(?:截止|提交|上交|完成)$", "", title).strip()
    if not title:
        title = " ".join(text.split())
    return title[:MAX_TITLE_LEN]


def parse_rule(text: str, today: Optional[date] = None) -> Dict:
    """规则解析主入口。返回可直接校验的任务草稿字典。"""
    today = today or date.today()
    due, fragment = parse_due_date(text, today)
    return {
        "title": parse_title(text, fragment),
        "course": parse_course(text),
        "priority": parse_priority(text),
        "due_date": due,
        "date_inferred": due is None,
    }

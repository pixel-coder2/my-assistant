"""规则解析器：不依赖大模型，从中文自然语言里抽取任务字段。

设计目标：作为 AI 功能不可用时的兜底路径。宁可抽不全，也不能让核心功能失效。
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Dict, Optional, Tuple

WEEKDAY_CN = {
    "一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6,
}
RELATIVE_DAYS = {"今天": 0, "今日": 0, "明天": 1, "明日": 1, "后天": 2, "大后天": 3}
PRIORITY_HIGH = ("重要", "紧急", "必交", "急", "ddl", "DDL")
PRIORITY_LOW = ("可选", "有空", "不急", "低优先级", "选做")


def _weekday_of_next_week(today: date, target_cn: str, weeks_ahead: int = 1) -> date:
    """计算下一个（或下 N 个）星期几对应的日期。"""
    target = WEEKDAY_CN[target_cn]
    monday = today - timedelta(days=today.weekday())
    result = monday + timedelta(days=7 * weeks_ahead + target)
    if result <= today:
        result += timedelta(days=7)
    return result


def parse_due_date(text: str, today: Optional[date] = None) -> Tuple[Optional[date], str]:
    """从文本中抽取截止日期，返回 (日期, 命中的片段)。未命中返回 (None, '')。"""
    today = today or date.today()

    # 1. 显式日期 2026-12-20 / 12月20日 / 12/20
    m = re.search(r"(\d{4})[-/年](\d{1,2})[-/月](\d{1,2})日?", text)
    if not m:
        m = re.search(r"(?<!\d)(\d{1,2})[月/-](\d{1,2})日?(?!\d)", text)
        if m:
            try:
                return date(today.year, int(m.group(1)), int(m.group(2))), m.group(0)
            except ValueError:
                return None, ""
    else:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3))), m.group(0)
        except ValueError:
            return None, ""

    # 2. 相对日期 今天/明天/后天
    for word, offset in RELATIVE_DAYS.items():
        if word in text:
            return today + timedelta(days=offset), word

    # 3. N 天后 / N 周后
    m = re.search(r"(\d+)\s*天后", text)
    if m:
        return today + timedelta(days=int(m.group(1))), m.group(0)
    m = re.search(r"(\d+)\s*周后", text)
    if m:
        return today + timedelta(weeks=int(m.group(1))), m.group(0)

    # 4. 下周三 / 周五 / 星期天
    m = re.search(r"(下{1,2}|本|这)?\s*(?:周|星期)\s*([一二三四五六日天])", text)
    if m:
        prefix, weekday = m.group(1) or "", m.group(2)
        weeks_ahead = 2 if prefix == "下下" else (1 if prefix == "下" else 0)
        if weeks_ahead == 0:
            target = WEEKDAY_CN[weekday]
            result = today + timedelta(days=(target - today.weekday()))
            if result <= today:
                result += timedelta(days=7)
            return result, m.group(0)
        return _weekday_of_next_week(today, weekday, weeks_ahead), m.group(0)

    # 5. 月底 / 月末
    if "月底" in text or "月末" in text:
        if today.month == 12:
            return date(today.year, 12, 31), "月底"
        return date(today.year, today.month + 1, 1) - timedelta(days=1), "月底"

    return None, ""


def parse_priority(text: str) -> str:
    if any(k in text for k in PRIORITY_HIGH):
        return "high"
    if any(k in text for k in PRIORITY_LOW):
        return "low"
    return "normal"


def parse_course(text: str) -> str:
    """抽取课程/标签，支持 #标签 与 【课程】两种写法。"""
    m = re.search(r"[#＃]\s*([^\s#，,。]{1,20})", text)
    if m:
        return m.group(1)
    m = re.search(r"【([^】]{1,20})】", text)
    if m:
        return m.group(1)
    return ""


def parse_title(text: str, date_fragment: str = "") -> str:
    """去掉日期片段、标签、优先级词和时间词，得到简洁标题；兜底为原文前 120 字。"""
    title = text
    if date_fragment:
        title = title.replace(date_fragment, " ")
    # 标签已由 parse_course 单独抽取，从标题中移除
    title = re.sub(r"[#＃]\s*[^\s#，,。:：]{1,20}", " ", title)
    title = re.sub(r"【[^】]{1,20}】", " ", title)
    noise = list(RELATIVE_DAYS) + [
        "重要", "紧急", "必交", "可选", "不急", "选做", "记得", "提醒我",
        "上午", "下午", "晚上", "中午", "点", "分",
    ]
    for word in noise:
        title = title.replace(word, " ")
    title = re.sub(r"\d+\s*(天后|周后|点|分)", " ", title)
    title = re.sub(r"(提交|交|截止|之前|前|完成|要做|前交)", " ", title)
    title = re.sub(r"[:：，,。.、；;]", " ", title)
    title = re.sub(r"\s+", " ", title).strip()
    if not title:
        title = text.strip()
    return title[:120]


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

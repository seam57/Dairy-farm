"""
AI এর উত্তর থেকে markdown চিহ্ন (**, #, *) সরিয়ে সুন্দর HTML বানায়।
Template এ ব্যবহার:  {% load ai_format %}  ...  {{ response|ai_format }}
"""
import re
from django import template
from django.utils.html import escape
from django.utils.safestring import mark_safe

register = template.Library()

H_STYLE = "font-weight:700;color:#065f46;margin:14px 0 6px;font-size:1.02rem;"
P_STYLE = "margin:0 0 8px;"
UL_STYLE = "margin:0 0 10px;padding-left:22px;"
LI_STYLE = "margin-bottom:5px;"
NUM_LINE = re.compile(r"^([0-9০-৯]+)[.)।]\s+(.*)$")


def _inline(text):
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)   # **bold**
    text = re.sub(r"__(.+?)__", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\w)\*(?!\s)(.+?)(?<!\s)\*(?!\w)", r"\1", text)  # *italic* → সাধারণ
    text = text.replace("**", "").replace("`", "")
    return text


def _is_title(raw):
    """পুরো লাইনটা bold বা ছোট শিরোনাম কিনা"""
    t = raw.strip()
    return (t.startswith("**") and t.endswith("**") and len(t) < 90) or t.endswith(":") and len(t) < 60


@register.filter
def ai_format(value):
    if not value:
        return ""
    text = re.sub(r"<think>.*?</think>", "", str(value), flags=re.S)
    text = escape(text)

    out, bullets = [], []

    def flush():
        if bullets:
            out.append(f'<ul style="{UL_STYLE}">' + "".join(
                f'<li style="{LI_STYLE}">{b}</li>' for b in bullets) + "</ul>")
            bullets.clear()

    for line in text.splitlines():
        raw = line.strip()
        if not raw or re.fullmatch(r"[-*_=]{3,}", raw) or raw.startswith("|"):
            flush()
            continue

        if raw.startswith("#"):                                   # # শিরোনাম
            flush()
            out.append(f'<div style="{H_STYLE}">{_inline(raw.lstrip("#").strip())}</div>')
        elif re.match(r"^[-*•●▪]\s+", raw):                        # - bullet
            bullets.append(_inline(re.sub(r"^[-*•●▪]\s+", "", raw)))
        elif NUM_LINE.match(raw) and (len(raw) < 70 or "**" in raw[:12]):   # ১. ছোট শিরোনাম
            flush()
            n, rest = NUM_LINE.match(raw).groups()
            out.append(f'<div style="{H_STYLE}">{n}. {_inline(rest)}</div>')
        elif _is_title(raw):
            flush()
            out.append(f'<div style="{H_STYLE}">{_inline(raw)}</div>')
        else:
            flush()
            out.append(f'<p style="{P_STYLE}">{_inline(raw)}</p>')
    flush()
    return mark_safe("".join(out))
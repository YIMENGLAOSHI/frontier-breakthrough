"""Frontier Word 报告构建器共用的 docx 工具。

这里的四个函数原先放在仓库之外的共享 worktree 里（
``.worktrees/provider-main-integration/research/physical-intuition``），
因此 `scripts/build_frontier_word.py` 与 155 个 ``*_word.py`` 测试都会
`ModuleNotFoundError: build_total_word`。现在把实现放回仓库，
让脚本与测试共用同一份代码。

本模块只用标准库（zipfile / re），不依赖 python-docx。
"""
from __future__ import annotations

import re
import zipfile
from pathlib import Path

_MATH_RE = re.compile(r"<m:oMath[ >]")
_TABLE_RE = re.compile(r"<w:tbl[ >]")
_DISPLAY_MATH_RE = re.compile(r"\\\[(.+?)\\\]", re.S)


def normalize_math_commands(text: str) -> str:
    """规整 Pandoc 的数学标记，保证每段公式都生成 Word 原生 oMath。

    * 独立公式 ``\\[ .. \\]`` → ``$$ .. $$``（跨行写法在 pandoc 里更容易被
      当成普通文本，换成 ``$$`` 后按 display math 解析）；
    * 行内公式 ``\\( .. \\)`` 原样保留：pandoc 默认启用
      ``tex_math_single_backslash``，``\\(..\\)`` 本身就是合法行内公式，
      改写反而会破坏调用方与测试对原文的断言。
    """
    return _DISPLAY_MATH_RE.sub(lambda match: "$$" + match.group(1) + "$$", text)


def audit_docx_package(path, expected) -> list[str]:
    """核对 docx 包里的原生公式 / 内嵌图片 / 原生表格数量。

    :param path: 待审计的 .docx
    :param expected: 形如 ``{"math": 2, "images": 1, "tables": 4}``
    :return: 错误描述列表；全部匹配时返回空列表
    """
    path = Path(path)
    if not path.is_file():
        return [f"文件不存在：{path}"]

    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        document_xml = archive.read("word/document.xml").decode("utf-8", errors="replace")

    actual = {
        "math": len(_MATH_RE.findall(document_xml)),
        "images": sum(
            1 for name in names
            if name.startswith("word/media/") and not name.endswith("/")
        ),
        "tables": len(_TABLE_RE.findall(document_xml)),
    }

    errors = []
    for key, want in expected.items():
        got = actual.get(key)
        if got != want:
            errors.append(f"{key} 数量不符：期望 {want}，实际 {got}")
    return errors


def paragraph_ancestor(element):
    """返回内联图形所在的最内层 ``w:p`` 元素；找不到时返回 None。"""
    current = element
    while current is not None:
        tag = getattr(current, "tag", None)
        if isinstance(tag, str) and tag.endswith("}p"):
            return current
        current = current.getparent()
    return None


def scale_extent(width, height, max_width, max_height):
    """按原始比例缩放 (width, height)，使其不超出给定的宽高上限。

    未超限时原样返回；返回值以 EMU 整数表示，可直接赋给 python-docx 的
    ``shape.width`` / ``shape.height``。
    """
    if width <= 0 or height <= 0:
        return width, height
    ratio = min(max_width / width, max_height / height)
    if ratio >= 1:
        return width, height
    return int(width * ratio), int(height * ratio)

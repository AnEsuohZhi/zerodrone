"""最小 KiCad S 表达式解析器 + 符号抽取工具。

只依赖标准库。用途：
  1. 从 KiCad 官方 .kicad_sym 中取出指定符号的原始 S 表达式文本，
     直接嵌入生成出来的 .kicad_sch 的 (lib_symbols ...) 段；
  2. 解析出 pin 的坐标 / 方向 / 名称 / 编号，供自动摆放与打标签用。

KiCad 10 的 .kicad_sym 里一个符号是：
  (symbol "NAME"
     (property "Reference" "U" ...)
     (property "Value" "..." ...)
     (symbol "NAME_0_1" ...图形...)
     (symbol "NAME_1_1" (pin ...) ...)
  )
顶层符号名不带单位后缀；单位符号名形如 NAME_0_1 / NAME_1_1。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path


# ---------------------------------------------------------------- S 表达式

_TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"|\(|\)|[^\s()]+')


def tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text)


def parse(text: str):
    """返回嵌套 list；字符串保留引号。"""
    stack: list[list] = [[]]
    for tok in tokenize(text):
        if tok == "(":
            new: list = []
            stack[-1].append(new)
            stack.append(new)
        elif tok == ")":
            if len(stack) == 1:
                raise ValueError("unbalanced ')'")
            stack.pop()
        else:
            stack[-1].append(tok)
    if len(stack) != 1:
        raise ValueError(f"unbalanced '(' ({len(stack) - 1} open)")
    return stack[0]


def unquote(tok: str) -> str:
    if tok.startswith('"') and tok.endswith('"'):
        return tok[1:-1].replace('\\"', '"').replace("\\\\", "\\")
    return tok


def head(node) -> str:
    return unquote(node[0]) if node and isinstance(node[0], str) else ""


def child(node, name: str):
    for item in node[1:]:
        if isinstance(item, list) and item and unquote(item[0]) == name:
            return item
    return None


def children(node, name: str):
    return [i for i in node[1:] if isinstance(i, list) and i and unquote(i[0]) == name]


def find_symbols(tree) -> list[list]:
    """顶层 (symbol ...) 节点（kicad_symbol_lib 的直接子节点）。"""
    if len(tree) == 1 and isinstance(tree[0], list) and head(tree[0]) == "kicad_symbol_lib":
        tree = tree[0]
    return [n for n in tree if isinstance(n, list) and head(n) == "symbol"]


def symbol_name(node) -> str:
    return unquote(node[1])


def raw_text(text: str, node) -> str:
    """把解析后的节点重新序列化（用于原样嵌入）。"""
    if not isinstance(node, list):
        return node
    return "(" + " ".join(raw_text(text, i) for i in node) + ")"


# ---------------------------------------------------------------- 符号对象


@dataclass
class Pin:
    number: str
    name: str
    x: float
    y: float
    angle: int
    length: float
    etype: str          # input / output / bidirectional / power_in / power_out / passive / ...
    unit: int = 0

    @property
    def outward(self) -> tuple[int, int]:
        """引脚从连接点伸向线端的方向（单位向量）。"""
        return {
            0: (1, 0),
            90: (0, 1),
            180: (-1, 0),
            270: (0, -1),
        }[self.angle % 360]

    @property
    def horizontal(self) -> bool:
        return self.angle % 180 == 0


@dataclass
class Symbol:
    lib_id: str                 # 例如 "Device:R"
    name: str                   # 符号名
    properties: dict[str, str]
    pins: list[Pin]
    body: str                   # 原始 S 表达式（顶层 symbol 节点）
    power: bool = False
    extends: str | None = None

    def pin_by_number(self, number: str) -> Pin:
        for p in self.pins:
            if p.number == str(number):
                return p
        raise KeyError(f"{self.lib_id}: no pin {number}")

    def pin(self, name: str) -> Pin:
        hits = [p for p in self.pins if p.name == name]
        if not hits:
            raise KeyError(f"{self.lib_id}: no pin named {name}")
        return hits[0]

    def pin_numbers(self) -> list[str]:
        return [p.number for p in self.pins]


class Library:
    """支持多个 .kicad_sym 文件，按 lib_id 取符号。"""

    def __init__(self, root: Path):
        self.root = Path(root)
        self._cache: dict[str, Symbol] = {}
        self._files: dict[str, list] = {}

    def _tree(self, lib: str):
        if lib not in self._files:
            path = self.root / f"{lib}.kicad_sym"
            if not path.exists():
                raise FileNotFoundError(path)
            self._files[lib] = parse(path.read_text(encoding="utf-8"))
        return self._files[lib]

    def get(self, lib_id: str) -> Symbol:
        if lib_id in self._cache:
            return self._cache[lib_id]
        if ":" not in lib_id:
            raise ValueError(f"lib_id must be 'Lib:Name': {lib_id}")
        lib, name = lib_id.split(":", 1)
        tree = self._tree(lib)
        for node in find_symbols(tree):
            if symbol_name(node) == name:
                sym = self._build(lib_id, node, tree)
                self._cache[lib_id] = sym
                return sym
        raise KeyError(f"{lib_id} not found")

    def _build(self, lib_id: str, node, tree) -> Symbol:
        props = {}
        for p in children(node, "property"):
            key = unquote(p[1])
            val = unquote(p[2]) if len(p) > 2 else ""
            props[key] = val

        pins: list[Pin] = []
        power = False
        # KiCad 10 把 power 标记放在 (power) 子节点
        if any(isinstance(i, list) and head(i) == "power" for i in node[1:]):
            power = True

        extends = None
        ext = child(node, "extends")
        if ext:
            extends = unquote(ext[1])

        def collect(unit_node, unit: int):
            for p in children(unit_node, "pin"):
                at = child(p, "at")
                length = child(p, "length")
                nm = child(p, "name")
                num = child(p, "number")
                pins.append(Pin(
                    number=unquote(num[1]) if num else "",
                    name=unquote(nm[1]) if nm else "",
                    x=float(at[1]), y=float(at[2]), angle=int(float(at[3])),
                    length=float(length[1]) if length else 0.0,
                    etype=unquote(p[1]),
                    unit=unit,
                ))

        for sub in children(node, "symbol"):
            sub_name = symbol_name(sub)
            m = re.search(r"_(\d+)_(\d+)$", sub_name)
            unit = int(m.group(1)) if m else 0
            collect(sub, unit)
        collect(node, 0)  # 少数符号把 pin 直接放在顶层

        # 去重（顶层 + 子符号可能重复）
        seen = set()
        uniq = []
        for p in pins:
            key = (p.number, round(p.x, 3), round(p.y, 3))
            if key in seen:
                continue
            seen.add(key)
            uniq.append(p)

        return Symbol(lib_id=lib_id, name=symbol_name(node), properties=props,
                      pins=uniq, body=raw_text(None, node), power=power, extends=extends)


def find_lib_root() -> Path:
    """按常见安装位置找 KiCad 官方符号目录。"""
    import os
    candidates = [
        Path(os.environ.get("KICAD10_SYMBOL_DIR", "")),
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/KiCad/10.0/share/kicad/symbols",
        Path("C:/Program Files/KiCad/10.0/share/kicad/symbols"),
        Path("/usr/share/kicad/symbols"),
        Path("/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols"),
    ]
    for c in candidates:
        if str(c) and (c / "Device.kicad_sym").exists():
            return c
    raise FileNotFoundError("KiCad symbol library not found; set KICAD10_SYMBOL_DIR")


def _num_key(s: str):
    try:
        return (0, int(s))
    except ValueError:
        return (1, s)


if __name__ == "__main__":
    import sys
    lib = Library(find_lib_root())
    for lib_id in sys.argv[1:]:
        s = lib.get(lib_id)
        print(f"== {lib_id}  ({len(s.pins)} pins)  power={s.power}")
        print("   props:", {k: v for k, v in s.properties.items()
                            if k in ("Reference", "Value", "Footprint", "Datasheet")})
        for p in sorted(s.pins, key=lambda p: (p.unit, _num_key(p.number))):
            print(f"   {p.number:>3} {p.name:<22} {p.etype:<12} at ({p.x:g},{p.y:g}) a={p.angle}")

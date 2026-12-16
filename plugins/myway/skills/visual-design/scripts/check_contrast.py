#!/usr/bin/env python3
"""CSS에서 글자색·배경색 쌍의 WCAG 대비를 라이트·다크 각각 계산한다. 표준 라이브러리만 쓴다.

사용: python check_contrast.py 스타일.css [--json]

읽는 것: 같은 규칙 안의 `color`와 `background(-color)` 쌍, `:root`의 사용자 정의 속성(`--x`)과 `var(--x[, 대체값])`,
`[data-theme=dark]`·`.dark`·`@media (prefers-color-scheme: dark)` 안의 덮어쓰기. 규칙에 색 하나만 있으면 쌍을 만들지 않는다.
기준: 본문 4.5:1, 큰 글자(24px 이상 또는 굵기 700 이상 18.66px 이상) 3:1. 글자색의 알파는 배경 위에 합성한다.
계산할 수 없는 것(그라디언트·이미지 배경, `color-mix`·`oklch`·`currentColor`, 풀리지 않는 변수, 알파 있는 배경)은
통과로 세지 않고 '계산 불가'로 따로 센다. 실제로 겹쳐 렌더되는 배경(스크림 합성 등)은 이 검사로 알 수 없다.
종료 코드: 0 계산한 쌍이 모두 통과하고 계산 불가가 없음, 1 기준 미달이 있음, 2 입력 오류, 3 기준 미달은 없으나 계산 불가가 있음(검증 미완료).
"""
from __future__ import annotations

import argparse
import colorsys
import json
import re
import sys
from pathlib import Path

NAMED = {"white": (255, 255, 255), "black": (0, 0, 0), "red": (255, 0, 0), "blue": (0, 0, 255), "green": (0, 128, 0), "gray": (128, 128, 128),
         "grey": (128, 128, 128), "silver": (192, 192, 192), "yellow": (255, 255, 0), "orange": (255, 165, 0), "navy": (0, 0, 128), "transparent": None}
MAX_BYTES = 8 * 1024 * 1024


def strip_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


MAX_NESTING = 20


def parse_blocks(css: str, ctx: tuple = ()) -> list[tuple[tuple, str, dict]]:
    """(문맥, 선택자, 선언) 목록. @media 등 중첩 블록을 문맥으로 쌓는다. 중첩이 MAX_NESTING을 넘으면 ValueError."""
    if len(ctx) > MAX_NESTING:
        raise ValueError("at-규칙 중첩이 너무 깊다")
    out, i, n = [], 0, len(css)
    while i < n:
        j = css.find("{", i)
        if j < 0:
            break
        head = css[i:j].strip()
        depth, k = 1, j + 1
        while k < n and depth:
            depth += {"{": 1, "}": -1}.get(css[k], 0)
            k += 1
        body = css[j + 1: k - 1]
        if head.startswith("@"):
            out.extend(parse_blocks(body, ctx + (head,)))
        else:
            decls = {}
            for part in body.split(";"):
                if ":" in part:
                    key, _, val = part.partition(":")
                    decls[key.strip().lower() if not key.strip().startswith("--") else key.strip()] = val.strip()
            out.append((ctx, head, decls))
        i = k
    return out


def is_dark(ctx: tuple, selector: str) -> bool:
    return any("prefers-color-scheme" in c and "dark" in c for c in ctx) or bool(re.search(r"(\.dark\b|\[data-(?:theme|color-scheme|mode)=[\"']?dark|\.theme-dark|\.dark-mode)", selector))


def is_root(selector: str) -> bool:
    return bool(re.fullmatch(r"\s*(:root|html|body|\*)?(\s*,\s*(:root|html|body|\*))*\s*", selector)) or ":root" in selector or "[data-theme" in selector or ".dark" in selector


def parse_color(value: str):
    """(r,g,b,a) 또는 None(투명) 또는 예외(계산 불가)."""
    v = value.strip().lower()
    if v in NAMED:
        c = NAMED[v]
        return None if c is None else (*c, 1.0)
    m = re.fullmatch(r"#([0-9a-f]{3,8})", v)
    if m:
        h = m.group(1)
        if len(h) in (3, 4):
            h = "".join(ch * 2 for ch in h)
        if len(h) in (6, 8):
            r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
            a = int(h[6:8], 16) / 255 if len(h) == 8 else 1.0
            return (r, g, b, a)
    m = re.fullmatch(r"rgba?\(\s*([\d.]+%?)[\s,]+([\d.]+%?)[\s,]+([\d.]+%?)(?:[\s,/]+([\d.]+%?))?\s*\)", v)
    if m:
        def ch(x):
            return float(x[:-1]) * 2.55 if x.endswith("%") else float(x)
        a = 1.0
        if m.group(4):
            a = float(m.group(4)[:-1]) / 100 if m.group(4).endswith("%") else float(m.group(4))
        return (ch(m.group(1)), ch(m.group(2)), ch(m.group(3)), a)
    m = re.fullmatch(r"hsla?\(\s*([\d.]+)(?:deg)?[\s,]+([\d.]+)%[\s,]+([\d.]+)%(?:[\s,/]+([\d.]+%?))?\s*\)", v)
    if m:
        r, g, b = colorsys.hls_to_rgb(float(m.group(1)) % 360 / 360, float(m.group(3)) / 100, float(m.group(2)) / 100)
        a = 1.0
        if m.group(4):
            a = float(m.group(4)[:-1]) / 100 if m.group(4).endswith("%") else float(m.group(4))
        return (r * 255, g * 255, b * 255, a)
    raise ValueError("계산 불가 색 표기: " + value[:30])


def resolve(value: str, variables: dict, depth: int = 0) -> str:
    def sub(m):
        name, fallback = m.group(1), m.group(2)
        if name in variables and depth < 8:
            return resolve(variables[name], variables, depth + 1)
        if fallback:
            return resolve(fallback.strip(), variables, depth + 1)
        raise ValueError("풀리지 않는 변수 " + name)
    return re.sub(r"var\(\s*(--[\w-]+)\s*(?:,\s*([^()]*(?:\([^()]*\)[^()]*)*))?\)", sub, value)


def luminance(rgb) -> float:
    def lin(c):
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(x) for x in rgb[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def ratio(fg, bg) -> float:
    a = fg[3]
    mixed = tuple(fg[i] * a + bg[i] * (1 - a) for i in range(3))
    l1, l2 = luminance(mixed), luminance(bg)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def font_info(decls: dict):
    size = decls.get("font-size", "")
    px = None
    m = re.fullmatch(r"([\d.]+)(px|pt|rem|em)", size.strip())
    if m:
        px = float(m.group(1)) * {"px": 1, "pt": 4 / 3, "rem": 16, "em": 16}[m.group(2)]
    w = decls.get("font-weight", "").strip().lower()
    bold = w in ("bold", "bolder") or (w.isdigit() and int(w) >= 700)
    return px, bold


def threshold(px, bold) -> float:
    if px is not None and (px >= 24 or (bold and px >= 18.66)):
        return 3.0
    return 4.5


def analyze(css: str) -> dict:
    blocks = parse_blocks(strip_comments(css))
    themes = {"light": {}, "dark": {}}
    for ctx, sel, decls in blocks:
        for k, v in decls.items():
            if k.startswith("--"):
                if is_dark(ctx, sel):
                    themes["dark"][k] = v
                elif is_root(sel):
                    themes["light"][k] = v
    themes["dark"] = {**themes["light"], **themes["dark"]}
    has_dark = any(is_dark(c, s) for c, s, _ in blocks)
    def base(sel: str) -> str:
        sel = re.sub(r"\[data-(?:theme|color-scheme|mode)=[\"']?dark[\"']?\]|\.dark-mode|\.theme-dark|\.dark\b", "", sel)
        return re.sub(r"\s+", " ", sel).strip()

    dark_override = {}
    for ctx, sel, decls in blocks:
        if is_dark(ctx, sel):
            dark_override.setdefault(base(sel), {}).update(decls)
    rows, uncomputable = [], []
    for theme in ("light", "dark"):
        if theme == "dark" and not has_dark:
            continue
        for ctx, sel, decls in blocks:
            if is_dark(ctx, sel) != (theme == "dark") and not (theme == "dark" and not is_dark(ctx, sel)):
                continue
            if theme == "dark" and not is_dark(ctx, sel):
                # 같은 선택자를 다크에서 덮어쓰면 덮어쓴 값을 합쳐 평가한다(라이트 값을 다크 쌍으로 잘못 보지 않는다)
                decls = {**decls, **dark_override.get(base(sel), {})}
            elif theme == "dark" and is_dark(ctx, sel) and not any(k in decls for k in ("color", "background", "background-color")):
                continue
            fg_raw = decls.get("color")
            bg_raw = decls.get("background-color") or (decls.get("background") if decls.get("background") and "gradient" not in decls["background"] and "url(" not in decls["background"] else None)
            if fg_raw is None or (bg_raw is None and not any("gradient" in decls.get(k, "") or "url(" in decls.get(k, "") for k in ("background", "background-image"))):
                continue
            name = f"{theme} {sel[:60]}"
            try:
                if bg_raw is None:
                    raise ValueError("그라디언트·이미지 배경")
                fg, bg = parse_color(resolve(fg_raw, themes[theme])), parse_color(resolve(bg_raw, themes[theme]))
                if fg is None or bg is None:
                    raise ValueError("투명 색")
                if bg[3] < 1:
                    raise ValueError("알파 있는 배경(아래 배경을 알 수 없음)")
                px, bold = font_info(decls)
                need = threshold(px, bold)
                r = ratio(fg, bg)
                rows.append({"where": name, "ratio": round(r, 2), "need": need, "status": "통과" if r >= need else "미달"})
            except ValueError as exc:
                uncomputable.append({"where": name, "reason": str(exc)})
    return {"themes_checked": ["light"] + (["dark"] if has_dark else []), "rows": rows, "uncomputable": uncomputable,
            "has_dark_theme": has_dark}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="CSS 색 쌍 WCAG 대비 계산")
    ap.add_argument("css", type=Path)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.css.stat().st_size > MAX_BYTES:
            raise ValueError("파일이 너무 크다")
        report = analyze(a.css.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError, RecursionError) as exc:
        print(f"입력 오류: {exc}", file=sys.stderr)
        return 2
    if not report["rows"] and not report["uncomputable"]:
        print("입력 오류: 글자색과 배경색이 함께 선언된 규칙이 없다(검사할 쌍 없음)", file=sys.stderr)
        return 2
    fails = [r for r in report["rows"] if r["status"] == "미달"]
    if a.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for r in fails:
            print(f"[미달] {r['where']} {r['ratio']}:1 < {r['need']}:1")
        for u in report["uncomputable"]:
            print(f"[계산 불가] {u['where']} {u['reason']}")
        print(f"계산 {len(report['rows'])}쌍(미달 {len(fails)}), 계산 불가 {len(report['uncomputable'])}쌍, 검사한 테마 {report['themes_checked']}. 실제 겹쳐 렌더되는 배경은 확인하지 않는다.")
    if fails:
        return 1
    return 3 if report["uncomputable"] else 0


if __name__ == "__main__":
    raise SystemExit(main())

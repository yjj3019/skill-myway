#!/usr/bin/env python3
"""스킬 폴더의 SKILL.md가 공개 형식과 호스트 제한을 지키는지 검사한다. 표준 라이브러리만 쓴다.

사용:
  python check_skill_md.py <스킬 폴더 또는 SKILL.md> [--json]

종료 코드: 0 오류 없음(경고는 있을 수 있음), 1 오류 있음, 2 입력 오류.

제한 값의 출처(2026-12-15에 읽음, 바뀔 수 있으니 다시 확인한다):
- Agent Skills 사양(agentskills.io/specification): name 1~64자·소문자·숫자·하이픈·앞뒤/연속 하이픈 금지·폴더명과 같음,
  description 1~1024자, compatibility 1~500자, metadata는 문자열 사전, 본문은 500줄 미만 권장(권고라서 경고로만 낸다).
- Claude Code 문서(code.claude.com/docs/en/skills): description과 when_to_use를 합쳐 1,536자까지만 목록에 실리고
  꺾쇠(<, >)는 &lt; &gt;로 보인다. 알려진 추가 키 14개는 같은 문서의 frontmatter 표에서 읽은 전부다(사양 6개와 합쳐 20개).
Codex·Grok의 별도 제한은 확인하지 못했다(NOT VERIFIED). 그래서 알 수 없는 키는 오류가 아니라 경고다.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SPEC_KEYS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
CLAUDE_CODE_KEYS = {
    "when_to_use", "argument-hint", "arguments", "disable-model-invocation", "user-invocable",
    "disallowed-tools", "model", "effort", "context", "agent", "hooks", "paths", "shell", "background",
}
NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
EMPHASIS = re.compile(r"절대|반드시|중요|꼭 |\bALWAYS\b|\bNEVER\b|\bMUST\b|\bCRITICAL\b|\bIMPORTANT\b")
OPTIONAL = re.compile(r"선택|들어 있지 않|없으면|없는 경우|optional|if present|if available", re.I)
TRIGGER = re.compile(r"사용한다|사용할 때|적용한다|요청|use when|when the user|when to use", re.I)
REF_RE = re.compile(r"(?<![\w/.-])((?:references|scripts|assets)/[\w./-]+)")
MAX_BODY_LINES, MAX_DESC, MAX_NAME, MAX_COMPAT, MAX_LISTING, EMPHASIS_LIMIT = 500, 1024, 64, 500, 1536, 8


def split_frontmatter(text: str):
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, text
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            return lines[1:index], "\n".join(lines[index + 1:])
    return None, text


def parse_frontmatter(lines: list[str]) -> tuple[dict, list[str]]:
    """단순 YAML만 읽는다. 최상위 `키: 값`, 따옴표, 들여쓴 줄은 앞 키의 덩어리로 둔다."""
    data: dict[str, object] = {}
    notes: list[str] = []
    key = None
    for raw in lines:
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if raw[0] in " \t":
            if key is None:
                notes.append("들여쓴 줄이 키 없이 시작함")
            elif isinstance(data.get(key), dict):
                sub = raw.strip().split(":", 1)
                if len(sub) == 2:
                    data[key][sub[0].strip()] = sub[1].strip().strip("\"'")
            else:
                data[key] = str(data[key]) + " " + raw.strip() if data[key] else raw.strip()
            continue
        if ":" not in raw:
            notes.append(f"키: 값 형식이 아닌 줄: {raw[:40]!r}")
            continue
        key, value = (part.strip() for part in raw.split(":", 1))
        if key in data:
            notes.append(f"중복 키: {key}")
        if value in (">", "|", ">-", "|-"):
            notes.append(f"{key}: 여러 줄 YAML 블록은 한 줄로 합쳐 검사함")
            data[key] = ""
        elif value == "":
            data[key] = {}
        else:
            data[key] = value[1:-1] if len(value) > 1 and value[0] == value[-1] and value[0] in "\"'" else value
    return data, notes


def check(target: Path, strict: bool = False) -> dict:
    skill_md = target / "SKILL.md" if target.is_dir() else target
    if skill_md.name != "SKILL.md" or not skill_md.is_file():
        raise ValueError(f"SKILL.md를 찾지 못했다: {target}")
    folder = skill_md.parent.resolve()
    text = skill_md.read_text(encoding="utf-8")
    errors: list[str] = []
    warnings: list[str] = []
    front_lines, body = split_frontmatter(text)
    if front_lines is None:
        return {"path": str(skill_md), "errors": ["--- 로 감싼 frontmatter가 없다"], "warnings": [], "stats": {}}
    data, notes = parse_frontmatter(front_lines)
    for note in notes:
        (errors if strict or note.startswith("중복 키") else warnings).append(note)

    name = data.get("name")
    if not isinstance(name, str) or not name:
        errors.append("name이 없다")
    else:
        if len(name) > MAX_NAME:
            errors.append(f"name이 {len(name)}자다(최대 {MAX_NAME}자)")
        if not NAME_RE.match(name):
            errors.append("name은 소문자·숫자·하이픈만 쓰고 앞뒤·연속 하이픈을 쓰지 않는다")
        if name != folder.name:
            errors.append(f"name({name})이 폴더명({folder.name})과 다르다")

    description = data.get("description")
    desc_len = len(description) if isinstance(description, str) else 0
    if not isinstance(description, str) or not description.strip():
        errors.append("description이 없거나 비어 있다")
    else:
        if desc_len > MAX_DESC:
            errors.append(f"description이 {desc_len}자다(사양 최대 {MAX_DESC}자)")
        if not TRIGGER.search(description):
            warnings.append("description에서 언제 쓰는지(발동 조건)가 보이지 않는다")
        if "<" in description or ">" in description:
            warnings.append("description의 꺾쇠는 Claude Code 목록에서 &lt; &gt;로 보인다")
    when_to_use = data.get("when_to_use")
    listing = desc_len + (len(when_to_use) if isinstance(when_to_use, str) else 0)
    if listing > MAX_LISTING:
        warnings.append(f"description+when_to_use가 {listing}자다(Claude Code 목록은 {MAX_LISTING}자에서 자른다)")

    compat = data.get("compatibility")
    if compat is not None and (not isinstance(compat, str) or not 1 <= len(compat) <= MAX_COMPAT):
        errors.append(f"compatibility는 1~{MAX_COMPAT}자 문자열이어야 한다")
    if "metadata" in data and not isinstance(data["metadata"], dict):
        errors.append("metadata는 키: 값 사전이어야 한다")
    unknown = sorted(set(data) - SPEC_KEYS - CLAUDE_CODE_KEYS)
    if unknown:
        warnings.append("확인된 목록에 없는 frontmatter 키: " + ", ".join(unknown) + " (호스트별로 다를 수 있음)")

    line_count = len(text.splitlines())
    if line_count > MAX_BODY_LINES:
        (errors if strict else warnings).append(f"SKILL.md가 {line_count}줄이다(사양은 {MAX_BODY_LINES}줄 미만을 권장, 상세는 references/로)")
    for line in body.splitlines():
        for found in REF_RE.finditer(line):
            ref = found.group(1).rstrip(".,)")
            tail = line[found.end():found.end() + 1]
            if tail in ("<", "*", "{", "[") or ref.endswith(("-", "/", "_")):
                continue  # 자리표시자나 폴더 이름은 파일 존재를 검사하지 않는다
            if (folder / ref).exists():
                continue
            if OPTIONAL.search(line) and not strict:
                warnings.append(f"선택으로 표시된 경로가 이 폴더에 없다(설치본에서 건너뛰는지 확인): {ref}")
            else:
                errors.append(f"본문이 가리키는 경로가 없다: {ref}")
    emphasis = len(EMPHASIS.findall(body))
    if emphasis > EMPHASIS_LIMIT:
        warnings.append(f"강조어가 {emphasis}회다. 어기면 안 되는 규칙은 문장 대신 검사기·권한 설정으로 옮긴다")
    return {"path": str(skill_md), "errors": errors, "warnings": warnings,
            "stats": {"lines": line_count, "description_chars": desc_len, "emphasis": emphasis}}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SKILL.md 형식·제한 검사")
    parser.add_argument("target", type=Path)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--strict", action="store_true", help="선택 표시로 깨진 경로를 봐주지 않고 줄 수 초과를 오류로 본다")
    args = parser.parse_args(argv)
    try:
        report = check(args.target, strict=args.strict)
    except (ValueError, OSError, UnicodeDecodeError) as exc:
        print(f"입력 오류: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for item in report["errors"]:
            print(f"오류: {item}")
        for item in report["warnings"]:
            print(f"경고: {item}")
        print(f"오류 {len(report['errors'])}건, 경고 {len(report['warnings'])}건 {report['stats']}")
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())

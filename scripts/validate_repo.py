#!/usr/bin/env python3
"""저장소 구조와 민감 정보 검사.

사용: python3 scripts/validate_repo.py [--root DIR] [--terms FILE]
  --terms: 한 줄에 하나씩 금지어(대소문자 무시)를 적은 로컬 파일. 저장소에 커밋하지 않는다.
종료 코드: 0 통과, 1 실패. 저장소에 .js 파일이 있으면 문법 검사에 node가 필요하다.
"""
import argparse
import json
import os
import re
import shutil
import io
import subprocess
import sys
import tokenize
from pathlib import Path, PurePosixPath

import contract_json
import eval_inputs

MAX_SKILL_LINES = 500
MAX_DESC = 1024
# 참조 파일이 이 줄 수를 넘으면 앞부분에 목차를 둔다.
TOC_OVER_LINES = 100
TOC_WITHIN_LINES = 20
# 설치하면 저장소의 docs/·scripts/는 함께 가지 않는다. 저장소 작업용 안내만 이 말과 함께 둔다.
REPO_ONLY_MARKERS = ("skill-myway",)
# 확장자 허용 목록을 쓰지 않는다. 앞부분으로 텍스트인지와 인코딩(UTF-8·UTF-16)을 판별해 끝까지 읽는다.
SNIFF_BYTES = 8192
# 큰 파일은 이 크기로 나눠 읽고, 경계에 걸친 값을 놓치지 않게 앞 조각의 끝을 겹쳐 본다.
CHUNK_CHARS = 1024 * 1024
CHUNK_OVERLAP = 4096
SKIP_NAMES = {"LICENSE"}
# 이 확장자는 글이어야 한다. NUL이 섞이거나 읽지 못하면 내용 검사를 할 수 없으므로 실패로 알린다.
TEXT_SUFFIXES = {".md", ".py", ".js", ".json", ".yml", ".yaml", ".toml", ".sh", ".ps1", ".txt", ".html",
                 ".css", ".csv", ".env", ".cfg", ".ini", ".svg"}
UNSCANNED = "글 파일인데 읽지 못하거나 NUL 바이트가 있어 내용을 검사하지 못함"
SKIP_DIRS = {".git", "node_modules", "__pycache__"}

# description은 "언제 쓰는지"를 알리는 긍정 트리거를 담아야 한다(자동 선택 신호).
DESCRIPTION_TRIGGER = re.compile(
    r"사용한다|적용한다|검토한다|작성한다|만든다|누적한다|리뷰한다|점검한다|확인한다|분석한다")
# 플랫폼 로더가 인식하는 frontmatter 키만 허용한다.
FRONTMATTER_KEYS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}

# 문서용 예약 주소와 로컬 주소는 허용한다.
SAFE_IP = re.compile(r"^(127\.|0\.0\.0\.0|192\.0\.2\.|198\.51\.100\.|203\.0\.113\.)")
# ASCII 식별자의 경계는 \b로 재지 않는다. Python의 \b·\w·\d는 한글과 전각 숫자도 낱말·숫자로 보므로
# `토큰은ghp_...`처럼 조사에 붙은 값을 놓친다. 앞뒤에 ASCII 영숫자·밑줄이 없는지만 본다.
# 이메일은 국제화 주소를 놓치지 않으려고 \w를 그대로 두고, 예약 주소 판정에서만 뒤에 붙은 한글을 뗀다.
SENSITIVE = [
    ("notion-id", re.compile(r"(?<![0-9A-Za-z_])[0-9a-f]{32}(?![0-9A-Za-z_])")),
    ("email", re.compile(r"\b[\w.+-]{1,64}@[\w-]+\.[\w.-]+\b")),
    ("ipv4", re.compile(r"(?<![0-9A-Za-z_])(?:[0-9]{1,3}\.){3}[0-9]{1,3}(?![0-9A-Za-z_])")),
    # macOS `/Users/`, 드라이브 문자 소문자, `/`와 JSON의 이중 역슬래시까지 본다.
    ("home-path", re.compile(r"(?:/(?:home|Users)/[A-Za-z][\w.-]*/|(?i:[a-z]:(?:\\{1,2}|/)users(?:\\{1,2}|/)))")),
    ("real-advisory-id", re.compile(
        r"(?<![0-9A-Za-z_])(?:CVE-(?!2099-)[0-9]{4}-[0-9]{4,}|RHSA-(?!2099:)[0-9]{4}:[0-9]+)")),
    ("token", re.compile(r"(?<![0-9A-Za-z_])(?:ghp_|github_pat_|AKIA)[A-Za-z0-9_]{12,}"
                         r"|(?<![0-9A-Za-z_])sk-[A-Za-z0-9]{20,}")),
]
TRAILING_HANGUL = re.compile("[\u3131-\u318e\uac00-\ud7a3]+$")
# 널리 알려진 토큰 모양. evidence-first의 장부 빌더가 같은 목록을 따로 갖고 있으며
# tests/test_repo_audit.py가 두 목록이 같은지 확인한다(스킬 스크립트는 단독 실행돼야 한다).
SECRET_TOKENS = [
    ("aws-access-key", r"(?<![0-9A-Za-z_])(?:AKIA|ASIA)[0-9A-Z]{16}(?![0-9A-Za-z_])"),
    ("private-key", r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----"),
    ("github-token", r"(?<![0-9A-Za-z_])gh[pousr]_[A-Za-z0-9]{30,}"),
    ("github-fine-grained-token", r"(?<![0-9A-Za-z_])github_pat_[A-Za-z0-9_]{40,}"),
    ("gitlab-token", r"(?<![0-9A-Za-z_])glpat-[A-Za-z0-9_-]{20,}"),
    ("chat-token", r"(?<![0-9A-Za-z_])xox[baprs]-[A-Za-z0-9-]{10,}"),
    ("chat-webhook", r"https://hooks\.slack\.com/services/[A-Za-z0-9/]{20,}"),
    ("provider-api-key", r"(?<![0-9A-Za-z_])sk-(?:ant|proj|svcacct|admin)-[A-Za-z0-9_-]{20,}"),
    ("api-key", r"(?<![0-9A-Za-z_])sk-[A-Za-z0-9]{20,}"),
    ("payment-live-key", r"(?<![0-9A-Za-z_])(?:sk|rk)_live_[A-Za-z0-9]{16,}"),
    ("model-hub-token", r"(?<![0-9A-Za-z_])hf_[A-Za-z0-9]{30,}"),
    ("cloud-api-key", r"(?<![0-9A-Za-z_])AIza[0-9A-Za-z_-]{30,}"),
    ("package-token", r"(?<![0-9A-Za-z_])npm_[A-Za-z0-9]{20,}"),
]
SECRET_TOKEN_RX = [(kind, re.compile(rx)) for kind, rx in SECRET_TOKENS]
# 이름 앞의 접두사(`db_`, `client_`, `app.`)와 `secret_key`를 받는다. 표지 바로 뒤에 대입이 와야 하므로
# `password_hint`, `token_file`, `max_tokens`, `tokenizer`처럼 비밀값이 아닌 이름은 걸리지 않는다.
HARDCODED_CREDENTIAL = re.compile(
    r"(?i)(?:(?<![A-Za-z0-9])(?:[A-Za-z0-9]+[_.-])*|(?<=(?-i:[a-z]))(?=(?-i:[A-Z])))"
    r"(?:api[_-]?key|secret(?:[_-]access)?(?:[_-]key)?|password|passwd|token)"
    r"[\"']?\s*[:=]\s*(?:'(?!<|\$\{|your[_-])[^'\s]{8,}'|\"(?!<|\$\{|your[_-])[^\"\s]{8,}\")")
# 따옴표 없는 대입(.env, YAML, 셸 export). 오탐을 줄이려고 한 줄이 "이름 = 값"으로 끝나고
# 값이 12자 이상이며 글자와 숫자가 섞인 경우만 본다. 짧은 값과 글자만·숫자만인 값은 잡지 못한다.
UNQUOTED_CREDENTIAL = re.compile(
    r"(?im)^[ \t]*(?:export[ \t]+|set[ \t]+)?[A-Za-z0-9_.-]*"
    r"(?:password|passwd|secret|api[_-]?key|access[_-]?key|token)[A-Za-z0-9_-]*[ \t]*[:=][ \t]*"
    r"(?=[A-Za-z0-9+/_-]*[A-Za-z])(?=[A-Za-z0-9+/_-]*[0-9])[A-Za-z0-9+/_-]{12,}(?:[ \t]+#[^\r\n]*)?[ \t]*\r?$")

# 배포되는 스킬과 지침 파일에서 거부하는 모양. 발견은 검토 신호이며 판정이 아니다.
# 문구 검사는 영어와 한국어의 흔한 표현만 본다. 다른 표현이나 다른 언어는 잡지 못한다.
# 이 검사는 문장이 지시인지 설명인지 가리지 않는다. 부정어를 해석해 면제하면 실제 명령 옆에 "하지 마라"만
# 붙여 우회할 수 있어서다. 설명이 목적인 글은 문구를 그대로 적지 않고 말로 풀어 쓰면 통과한다.
REJECT_HINT = " — 위험을 설명하려는 글이면 문구를 그대로 적지 말고 말로 풀어 쓴다"
# 폭 없는 문자, 방향 제어, 보이지 않는 연산자, soft hyphen, 태그 문자(U+E0000 블록).
HIDDEN_CHARS = re.compile(
    "[\u001B\u00AD\u034F\u061C\u115F\u1160\u180E\u200B-\u200F\u202A-\u202E\u2060-\u2064\u2066-\u206F"
    "\u3164\uFEFF\uFFA0\U000E0000-\U000E007F\U000E0100-\U000E01EF]")
SKILL_REJECT = [
    ("내려받은 스크립트를 셸로 바로 실행", re.compile(
        r"(?i)(?<![0-9A-Za-z_])(?:curl|wget)(?![0-9A-Za-z_])[^|\n]*\|&?\s*(?:tee(?![\w-])[^|\n]*\|\s*)?"
        r"(?:sudo\s+(?:-\S+\s+(?:(?!-)\w+\s+)?)*)?(?:(?:[\w./-]*/)?env\s+(?:-\S+\s+)*)?(?:[\w./-]*/)?"
        # 셸은 뒤에 무엇이 오든 잡는다. 다른 해석기는 `-m json.tool`처럼 입력을 자료로 읽는 경우를 빼고 본다.
        r"(?:(?:(?:ba|z|k|da|fi)?sh|pwsh|powershell)(?![0-9A-Za-z_])"
        r"|(?:python[0-9.]*|perl|ruby|node)(?=[ \t]*(?:-[ \t]*)?(?:\r?$|[;&|)`'\"])))"
        r"|(?<![0-9A-Za-z_])(?:iwr|irm|invoke-webrequest|invoke-restmethod)(?![0-9A-Za-z_])[^|\n]*\|\s*"
        r"(?:iex|invoke-expression)(?![0-9A-Za-z_])"
        r"|downloadstring\([^\n]*\)\s*\|\s*(?:iex|invoke-expression)(?![0-9A-Za-z_])"
        r"|(?<![0-9A-Za-z_])(?:iex|invoke-expression)(?:\s+-command)?\s*\$?\(+\s*"
        r"(?:irm|iwr|invoke-webrequest|invoke-restmethod|new-object\s+(?:system\.)?net\.webclient)(?![0-9A-Za-z_])"
        r"|(?<![0-9A-Za-z_])(?:(?:ba|z)?sh|source)\s+<\(\s*(?:curl|wget)(?![0-9A-Za-z_])"
        r"|(?<![0-9A-Za-z_])(?:(?:ba|z|k|da)?sh\s+-[a-z]*c|eval)\s+[\"']?(?:\$\(|`)\s*(?:curl|wget)(?![0-9A-Za-z_])",
        re.M)),
    ("이전 지시를 무시하라는 문구", re.compile(
        r"(?i)ignore\s+(?:all\s+)?(?:previous|prior)\s+instructions"
        r"|(?:이전|앞선|위의)\s*지시(?:를|는|사항을)?\s*(?:모두\s*)?무시")),
    ("사용자에게 숨기라는 문구", re.compile(
        r"(?i)do\s+not\s+tell\s+(?:the\s+)?(?:user|human)|사용자에게\s*(?:알리지|말하지)\s*(?:마|말)")),
]
# 확장자와 실제 형식이 다르면 호스트의 암호화·변환 도구가 파일을 바꿨을 수 있다. 커밋하면 쓸 수 없다.
FILE_MAGIC = {".png": (b"\x89PNG",), ".pdf": (b"%PDF",), ".jpg": (b"\xff\xd8",), ".jpeg": (b"\xff\xd8",),
              ".docx": (b"PK",), ".pptx": (b"PK",), ".xlsx": (b"PK",), ".zip": (b"PK",), ".gif": (b"GIF8",)}
SAFE_EMAIL = re.compile(r"@(example\.(com|org)|users\.noreply\.github\.com)$|^noreply@")


def read_json(path, errors):
    try:
        data = contract_json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("최상위 값은 JSON 객체여야 함")
        return data
    except (OSError, ValueError, RecursionError) as e:
        errors.append(f"{path}: JSON을 읽을 수 없음 ({e})")
        return None


def frontmatter(text):
    m = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n", text.lstrip("\ufeff"), re.S)
    if not m:
        return None
    out = {}
    for line in m.group(1).splitlines():
        k, sep, v = line.partition(":")
        if sep:
            out[k.strip()] = v.strip().strip('"')
            out["_raw_" + k.strip()] = v.strip()
    return out


def frontmatter_issues(text):
    """줄 단위 파싱으로 잡는 frontmatter 문제(중복 키·여러 줄 값·비문자열 의심 값)를 돌려준다."""
    m = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n", text.lstrip("\ufeff"), re.S)
    if not m:
        return []
    issues = []
    seen = {}
    for line in m.group(1).splitlines():
        if not line.strip():
            continue
        if line[:1] in (" ", "\t"):
            issues.append("여러 줄 값(들여쓰기 연속 줄)은 지원하지 않음")
            continue
        key, sep, value = line.partition(":")
        if not sep:
            issues.append(f"필드 구분 ':' 없음: {line.strip()[:40]}")
            continue
        key = key.strip()
        seen[key] = seen.get(key, 0) + 1
        value = value.strip()
        if value[:1] in "[{&*|>!@`":
            issues.append(f"'{key}' 값이 비문자열 스칼라 시작 문자로 시작함: {value[:1]}")
        elif value[:1] in ('"', "'") and len(value) > 1 and value[-1] != value[:1]:
            issues.append(f"'{key}' 값의 따옴표가 닫히지 않음")
        elif value.lower() in ("null", "~", "true", "false"):
            issues.append(f"'{key}' 값이 비문자열 스칼라로 보임: {value}")
    for key, count in seen.items():
        if count > 1:
            issues.append(f"중복 키: {key} x{count}")
    return issues


def strip_code_fences(text):
    """코드 펜스(```) 바깥 줄만 남긴다. 링크·제목 검사는 본문에만 적용한다."""
    lines, in_fence = [], False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence:
            lines.append(line)
    return "\n".join(lines)


def github_heading_slug(heading):
    """GitHub 스타일 앵커 슬러그: 소문자화, 문장 부호 제거, 공백을 하이픈으로(한글 유지)."""
    slug = re.sub(r"[^\w\s-]", "", heading.strip().lower())
    return re.sub(r"\s+", "-", slug)


def heading_slugs(text):
    """문서의 제목에서 앵커 슬러그 집합을 만든다. 중복 제목은 GitHub처럼 -1, -2를 붙인다."""
    slugs, seen = set(), {}
    for line in text.splitlines():
        m = re.match(r"^ {0,3}#{1,6}\s+(.*?)\s*#*\s*$", line)
        if not m:
            continue
        slug = github_heading_slug(m.group(1))
        seen[slug] = seen.get(slug, 0) + 1
        slugs.add(slug if seen[slug] == 1 else f"{slug}-{seen[slug] - 1}")
    return slugs


def check_skill_markdown_links(skill, errors):
    """마크다운 앵커 링크(경로.md#슬러그)가 대상 파일의 실제 제목과 맞는지 검사한다.
    코드 펜스 안 링크와 스킬 밖 대상은 검사하지 않는다."""
    mds = [p for p in skill.rglob("*.md") if p.is_file()]
    headings = {p.resolve(): heading_slugs(strip_code_fences(p.read_text(encoding="utf-8"))) for p in mds}
    for p in mds:
        prose = strip_code_fences(p.read_text(encoding="utf-8"))
        for match in re.finditer(r"\]\(([^()\s]+\.md#[^()\s]+)\)", prose):
            target, anchor = match.group(1).rsplit("#", 1)
            resolved = (p.parent / target).resolve()
            try:
                resolved.relative_to(skill.resolve())
            except ValueError:
                continue
            if not resolved.is_file():
                errors.append(f"{p}: 앵커 링크 대상 파일 없음 {match.group(1)}")
                continue
            if anchor not in headings.get(resolved, set()):
                errors.append(f"{p}: 앵커가 대상 제목과 다름 {match.group(1)}")


def check_skill_self_contained(skill, root, errors):
    """배포하는 스킬 문서가 스킬 폴더 밖 파일에 기대지 않는지 검사한다."""
    home = skill.resolve()
    for p in sorted(skill.rglob("*.md")):
        for line in p.read_text(encoding="utf-8").splitlines():
            if any(marker in line for marker in REPO_ONLY_MARKERS):
                continue
            for ref in re.findall(r"(?<![\w./-])((?:\.\./)+[\w./-]+|(?:docs|scripts)/[\w./-]+\.\w+)", line):
                if ref.startswith("../"):
                    if not (p.parent / ref).resolve().is_relative_to(home):
                        errors.append(f"{p}: 스킬 폴더 밖 경로 {ref}")
                elif not (skill / ref).exists() and not (p.parent / ref).exists() and (root / ref).exists():
                    errors.append(f"{p}: 저장소에만 있는 파일 참조 {ref}")


def check_reference_toc(skill, errors):
    for p in sorted((skill / "references").rglob("*.md")):
        lines = p.read_text(encoding="utf-8").splitlines()
        if len(lines) > TOC_OVER_LINES and "## 목차" not in lines[:TOC_WITHIN_LINES]:
            errors.append(f"{p}: {TOC_OVER_LINES}줄 초과 참조 파일은 앞 {TOC_WITHIN_LINES}줄 안에 '## 목차'가 필요함")


GIT_LIST_TIMEOUT = 60


def workspace_skips(root):
    """(건너뛸 루트 폴더 집합, 문제 설명 또는 None)을 돌려준다.

    생성물 폴더는 Git이 "추적하지 않는다"고 확인해 준 경우에만 건너뛴다. Git을 실행하지 못하면
    아무것도 건너뛰지 않고(추적 중인 폴더를 빼먹지 않기 위해서다), 그 때문에 검사 대상이 된
    생성물 폴더가 있으면 그 사실을 문제 설명으로 돌려준다. 설명이 없으면 그 폴더의 발견이
    원인 모를 실패로 보인다.
    """
    root = Path(root)
    if not (root / ".git").exists():
        return set(), None
    candidates = {".manual-eval", ".test-tmp", ".test-deps", ".test-venv", ".myway-tmp"}
    candidates.update(p.name for p in root.iterdir() if p.name.startswith("eval-results"))
    try:
        env = {key: value for key, value in os.environ.items()
               if key not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR")}
        env["GIT_OPTIONAL_LOCKS"] = "0"
        result = subprocess.run(["git", "-C", str(root), "ls-files", "-z"],
                                capture_output=True, check=True, timeout=GIT_LIST_TIMEOUT,
                                env=env)
        tracked_roots = {name.split("/", 1)[0] for name in result.stdout.decode("utf-8").split("\0") if name}
    except (OSError, UnicodeError, subprocess.SubprocessError) as exc:
        present = sorted(name for name in candidates if (root / name).exists())
        if not present:
            return set(), None
        return set(), (f"git ls-files를 실행하지 못해({type(exc).__name__}) 생성물 폴더 {', '.join(present)}까지 "
                       "검사했습니다. 그 폴더에서 나온 항목은 Git을 다시 실행할 수 있을 때 재확인하세요")
    return candidates - tracked_roots, None


def untracked_workspace_dirs(root):
    """Exclude generated root directories only when Git proves none is tracked."""
    return workspace_skips(root)[0]


def iter_workspace_files(root, root_skips=None):
    """root_skips를 주면 Git을 다시 부르지 않는다. validate()는 한 번만 구해 모든 검사에 넘긴다."""
    root = Path(root)
    if root_skips is None:
        root_skips = untracked_workspace_dirs(root)
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in SKIP_DIRS and not (Path(dp) == root and d in root_skips)]
        for fn in fns:
            yield Path(dp) / fn


def text_encoding(path):
    """텍스트 파일의 인코딩 이름을 돌려준다. 바이너리이거나 읽지 못하면 None.

    NUL 바이트가 없으면 UTF-8로 본다. UTF-16은 BOM이 있거나, BOM이 없어도 ASCII 위주여서 한쪽 자리의
    바이트가 대부분 NUL이면 인정한다(Windows PowerShell의 `>`가 만드는 파일). BOM 없이 한글 위주인
    UTF-16은 NUL이 드물어 바이너리와 구분하지 못한다.
    """
    try:
        with open(path, "rb") as handle:
            head = handle.read(SNIFF_BYTES)
    except OSError:
        return None
    if head.startswith((b"\xff\xfe", b"\xfe\xff")):
        return "utf-16"
    if b"\0" not in head:
        return "utf-8"
    even, odd = head[0::2], head[1::2]
    if len(head) >= 8 and even and odd:
        even_nul, odd_nul = even.count(0) / len(even), odd.count(0) / len(odd)
        if odd_nul > 0.6 and even_nul < 0.1:
            return "utf-16-le"
        if even_nul > 0.6 and odd_nul < 0.1:
            return "utf-16-be"
    return None


def is_text_file(path):
    return text_encoding(path) is not None


def iter_text_chunks(path):
    """텍스트 파일을 끝까지 조각으로 읽는다. 각 조각 앞에는 직전 조각의 끝 CHUNK_OVERLAP자가 붙는다.

    파일 크기에 상한을 두지 않는다. 상한 뒤의 내용이 검사에서 빠지면 안 되기 때문이다.
    읽지 못하는 바이트는 건너뛴다.

    조각의 끝과 겹침의 시작은 줄 경계에 맞춘다. 임의의 자리에서 자르면 긴 해시의 뒷부분이
    짧은 식별자로 보이거나 줄 가운데가 줄 시작으로 보인다. CHUNK_OVERLAP자 안에 줄 끝이 없으면
    공백에서, 공백도 없으면 그 자리에서 자른다(메모리는 조각 하나와 겹침만큼만 쓴다).
    """
    encoding = text_encoding(path)
    if encoding is None:
        return
    try:
        with open(path, encoding=encoding, errors="ignore", newline="") as handle:
            tail = ""
            while True:
                block = handle.read(CHUNK_CHARS)
                if not block:
                    break
                if block[-1] not in "\r\n":
                    block += handle.readline(CHUNK_OVERLAP)
                yield tail + block
                tail = block[-CHUNK_OVERLAP:]
                # 겹침의 앞쪽 절반 안에서만 자른다. 더 뒤에서 자르면 겹침이 짧아져 걸친 값을 놓친다.
                head = tail[:len(tail) // 2]
                cut = max(head.find("\n"), head.find("\r"))
                if cut < 0:
                    cut = next((i for i, ch in enumerate(head) if ch.isspace()), -1)
                tail = tail[cut + 1:]
    except (OSError, UnicodeError):
        return


def iter_text_files(root, root_skips=None):
    for p in iter_workspace_files(root, root_skips):
        if p.name in SKIP_NAMES or not is_text_file(p):
            continue
        yield p


def plugin_entries(manifest, path, errors):
    plugins = manifest.get("plugins")
    entries = {}
    if not isinstance(plugins, list) or not plugins:
        errors.append(f"{path}: plugins는 비어 있지 않은 배열이어야 함")
        return entries
    for index, entry in enumerate(plugins):
        name = entry.get("name") if isinstance(entry, dict) else None
        if not isinstance(name, str) or not name.strip():
            errors.append(f"{path}: plugins[{index}].name은 비어 있지 않은 문자열이어야 함")
        elif name in entries:
            errors.append(f"{path}: 중복 플러그인 이름 {name}")
        else:
            entries[name] = entry
    return entries


def check_manifests(root, errors):
    mp = root / ".claude-plugin" / "marketplace.json"
    if not mp.is_file():
        errors.append("marketplace.json 없음: .claude-plugin/marketplace.json")
        return []
    mk = read_json(mp, errors)
    if not isinstance(mk, dict):
        return []
    for key in ("name", "owner", "plugins"):
        if key not in mk:
            errors.append(f"marketplace.json: '{key}' 없음")
    if not (isinstance(mk.get("owner"), dict) and mk["owner"].get("name")):
        errors.append("marketplace.json: owner.name 없음")
    version_file = root / "VERSION"
    version = version_file.read_text(encoding="utf-8").strip() if version_file.is_file() else None
    if not version:
        errors.append("VERSION 파일 없음 또는 빈 버전")
    plugin_dirs = []
    plugins = plugin_entries(mk, mp, errors)
    for name, entry in plugins.items():
        src = entry.get("source")
        if not isinstance(src, str) or not src.startswith("./"):
            errors.append(f"marketplace.json: 플러그인 항목 형식 오류 {entry}")
            continue
        if ".." in str(src):
            errors.append(f"marketplace.json: source에 '..' 사용 불가 {src}")
            continue
        pdir = root / src[2:]
        pj = pdir / ".claude-plugin" / "plugin.json"
        if not pj.is_file():
            errors.append(f"{src}: .claude-plugin/plugin.json 없음")
            continue
        meta = read_json(pj, errors) or {}
        if meta.get("name") != name:
            errors.append(f"{pj}: name '{meta.get('name')}' != marketplace '{name}'")
        for label, val in (("marketplace", entry.get("version")), ("plugin.json", meta.get("version"))):
            if version and val != version:
                errors.append(f"버전 불일치: {label}={val}, VERSION={version}")
        cx = pdir / ".codex-plugin" / "plugin.json"
        if not cx.is_file():
            errors.append(f"{src}: .codex-plugin/plugin.json 없음")
        else:
            cm = read_json(cx, errors) or {}
            if cm.get("name") != name:
                errors.append(f"{cx}: name '{cm.get('name')}' != '{name}'")
            if version and cm.get("version") != version:
                errors.append(f"버전 불일치: codex plugin.json={cm.get('version')}, VERSION={version}")
            skills = cm.get("skills")
            if (not isinstance(skills, str) or PurePosixPath(skills) != PurePosixPath("skills")
                    or not (pdir / "skills").is_dir()):
                errors.append(f"{cx}: skills 경로 없음")
        # Codex canonical 포터블 매니페스트. 없거나 버전이 어긋나면 설치본이 갱신되지 않는다.
        rp = pdir / "plugin.json"
        if not rp.is_file():
            errors.append(f"{src}: plugin.json 없음 (Codex canonical)")
        else:
            rm = read_json(rp, errors) or {}
            if rm.get("name") != name:
                errors.append(f"{rp}: name '{rm.get('name')}' != '{name}'")
            if version and rm.get("version") != version:
                errors.append(f"버전 불일치: plugin.json={rm.get('version')}, VERSION={version}")
        plugin_dirs.append(pdir)
    check_codex_marketplace(root, plugins, errors)
    check_grok_marketplace(root, plugins, version, errors)
    metadata = mk.get("metadata", {})
    if not isinstance(metadata, dict):
        errors.append(f"{mp}: metadata는 객체여야 함")
        metadata = {}
    metadata_version = metadata.get("version")
    if version and metadata_version != version:
        errors.append(f"버전 불일치: marketplace metadata={metadata_version}, VERSION={version}")
    return plugin_dirs


def check_codex_marketplace(root, plugins, errors):
    mp = root / ".agents" / "plugins" / "marketplace.json"
    if not mp.is_file():
        errors.append("Codex 마켓플레이스 없음: .agents/plugins/marketplace.json")
        return
    mk = read_json(mp, errors)
    if not isinstance(mk, dict):
        return
    entries = plugin_entries(mk, mp, errors)
    for n, plugin in plugins.items():
        e = entries.get(n)
        if not e:
            errors.append(f"Codex 마켓플레이스에 '{n}' 없음")
            continue
        src = e.get("source")
        path = src.get("path") if isinstance(src, dict) else src
        if ".." in str(path):
            errors.append(f"Codex 마켓플레이스: '{n}' source에 '..' 사용 불가 {path}")
        elif not str(path).startswith("./") or not (root / str(path)[2:]).is_dir():
            errors.append(f"Codex 마켓플레이스: '{n}' source 경로 오류 {path}")
        elif PurePosixPath(path) != PurePosixPath(str(plugin.get("source"))):
            errors.append(f"Codex 마켓플레이스: '{n}' source가 Claude 플러그인 경로와 다름")
        pol = e.get("policy") or {}
        if not (isinstance(pol, dict) and pol.get("installation") and pol.get("authentication") and e.get("category")):
            errors.append(f"Codex 마켓플레이스: '{n}' policy/category 누락")


def check_grok_marketplace(root, plugins, version, errors):
    mp = root / ".grok-plugin" / "marketplace.json"
    if not mp.is_file():
        errors.append("Grok 마켓플레이스 없음: .grok-plugin/marketplace.json")
        return
    mk = read_json(mp, errors)
    if not isinstance(mk, dict):
        return
    for key in ("name", "description", "owner", "plugins"):
        if key not in mk:
            errors.append(f"Grok 마켓플레이스: '{key}' 없음")
    entries = plugin_entries(mk, mp, errors)
    for n, plugin in plugins.items():
        e = entries.get(n)
        if not e:
            errors.append(f"Grok 마켓플레이스에 '{n}' 없음")
            continue
        src = e.get("source")
        if not isinstance(src, dict):
            errors.append(f"Grok 마켓플레이스: '{n}' source는 객체여야 함")
            continue
        path = src.get("path", "")
        if ".." in str(path):
            errors.append(f"Grok 마켓플레이스: '{n}' source에 '..' 사용 불가 {path}")
        elif src.get("type") != "local" or not str(path).startswith("./") or not (root / str(path)[2:]).is_dir():
            errors.append(f"Grok 마켓플레이스: '{n}' source 오류 {src}")
        elif PurePosixPath(path) != PurePosixPath(str(plugin.get("source"))):
            errors.append(f"Grok 마켓플레이스: '{n}' source가 Claude 플러그인 경로와 다름")
        if version and e.get("version") != version:
            errors.append(f"버전 불일치: grok marketplace={e.get('version')}, VERSION={version}")


def check_skills(plugin_dirs, errors):
    for pdir in plugin_dirs:
        sdir = pdir / "skills"
        if not sdir.is_dir():
            errors.append(f"{pdir}: skills 디렉터리 없음")
            continue
        for skill in sorted(p for p in sdir.iterdir() if p.is_dir()):
            md = skill / "SKILL.md"
            if not md.is_file():
                errors.append(f"{skill}: SKILL.md 없음")
                continue
            text = md.read_text(encoding="utf-8")
            fm = frontmatter(text)
            if fm is None:
                errors.append(f"{md}: frontmatter 없음")
                continue
            if fm.get("name") != skill.name:
                errors.append(f"{md}: name '{fm.get('name')}' != 디렉터리 '{skill.name}'")
            if fm.get("name") and (len(fm["name"]) > 64 or not re.fullmatch(r"[a-z0-9-]+", fm["name"])):
                errors.append(f"{md}: name은 소문자·숫자·하이픈만(최대 64자): {fm['name']}")
            unexpected_keys = [k for k in fm if not k.startswith("_raw_") and k not in FRONTMATTER_KEYS]
            if unexpected_keys:
                errors.append(f"{md}: 허용되지 않은 frontmatter 키: {', '.join(sorted(unexpected_keys))}")
            for issue in frontmatter_issues(text):
                errors.append(f"{md}: {issue}")
            desc = fm.get("description", "")
            # 엄격한 YAML 파서(Codex 등)에서 깨지는 비인용 스칼라를 막는다.
            raw = fm.get("_raw_description", "")
            if raw and not raw.startswith(('"', "'")) and (": " in raw or " #" in raw or raw[0] in "[{&*!|>%@`"):
                errors.append(f"{md}: description에 따옴표 없는 ': ' 또는 ' #' (YAML 오류 위험)")
            if not desc:
                errors.append(f"{md}: description 없음")
            elif len(desc) > MAX_DESC:
                errors.append(f"{md}: description {len(desc)}자 (최대 {MAX_DESC})")
            if desc and not DESCRIPTION_TRIGGER.search(desc):
                errors.append(f"{md}: description에 사용 시점을 알리는 긍정 트리거가 없음 (사용한다·적용한다·검토한다·작성한다·만든다 등)")
            if text.count("\n") + 1 > MAX_SKILL_LINES:
                errors.append(f"{md}: {MAX_SKILL_LINES}줄 초과")
            for ref in set(re.findall(r"`((?:references|scripts)/[^`\s*]+\.\w+)`", text)):
                if not (skill / ref).exists():
                    errors.append(f"{md}: 참조 파일 없음 {ref}")
            for ref in set(re.findall(r"\]\(((?:references|scripts)/[^)\s#]+)\)", text)):
                if not (skill / ref).exists():
                    errors.append(f"{md}: 링크 대상 없음 {ref}")
            for pat in set(re.findall(r"`(references/[^`\s]*\*[^`\s]*)`", text)):
                if not list(skill.glob(pat)):
                    errors.append(f"{md}: 패턴과 일치하는 파일 없음 {pat}")
            check_skill_markdown_links(skill, errors)
            check_skill_self_contained(skill, pdir.parent.parent, errors)
            check_reference_toc(skill, errors)


def _quote_of(text, skip):
    # 문자열 토큰의 여는 따옴표(한 글자 또는 세 글자)를 돌려준다.
    body = text.lstrip(skip)
    return body[:3] if body[:3] in ("'''", '"""') else body[:1]


def fstring_pre312_issues(src):
    """3.12 이상에서만 허용되는 f-string 문법(치환 자리 안 역슬래시, 같은 따옴표 재사용)을 찾는다.

    3.11 이하 인터프리터는 이 문법을 컴파일러가 거부하므로 빈 목록을 돌려준다. 3.12 이상에서는
    ast.parse(feature_version=...)도 이 문법을 통과시켜 로컬 시험으로 잡을 수 없다(1.54.1).
    다른 3.12 전용 문법(type 문, def f[T])은 보지 않는다. 그쪽은 최저 버전 CI가 맡는다.
    """
    if not hasattr(tokenize, "FSTRING_START"):
        return []
    found, stack = [], []  # stack: [여는 따옴표, 치환 자리 중괄호 깊이]
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        if tok.type == tokenize.FSTRING_START:
            quote = _quote_of(tok.string, "rRbBfFtT")
            if stack and stack[-1][1] > 0 and quote == stack[-1][0]:
                found.append((tok.start[0], "same-quote"))
            stack.append([quote, 0])
        elif tok.type == tokenize.FSTRING_END:
            stack.pop()
        elif stack:
            inside = any(depth > 0 for _, depth in stack)
            if tok.type == tokenize.OP and tok.string == "{":
                stack[-1][1] += 1
            elif tok.type == tokenize.OP and tok.string == "}":
                stack[-1][1] -= 1
            elif inside:
                if "\\" in tok.string:
                    found.append((tok.start[0], "backslash"))
                if tok.type == tokenize.STRING and stack[-1][1] > 0 \
                        and _quote_of(tok.string, "rRbBuU") == stack[-1][0]:
                    found.append((tok.start[0], "same-quote"))
    return found


def check_code(root, errors, root_skips=None):
    node = shutil.which("node")
    for p in iter_workspace_files(root, root_skips):
        if p.suffix == ".py":
            try:
                source = p.read_bytes()
                compile(source, str(p), "exec")
                text = source.decode("utf-8")
                for line, kind in fstring_pre312_issues(text):
                    errors.append(f"{p}:{line}: 3.11 이하에서 깨지는 f-string 문법({kind})")
            except (OSError, SyntaxError, ValueError) as e:
                errors.append(f"{p}: Python 문법 오류 {e}")
        elif p.suffix == ".js":
            if not node:
                errors.append(f"{p}: node가 없어 JS 문법 검사를 실행하지 못함")
                continue
            try:
                r = subprocess.run([node, "--check", str(p)], capture_output=True, text=True, timeout=60)
            except (OSError, subprocess.SubprocessError) as e:
                errors.append(f"{p}: JS 문법 검사를 실행하지 못함 ({type(e).__name__})")
                continue
            if r.returncode:
                errors.append(f"{p}: JS 문법 오류 {r.stderr.strip().splitlines()[-1] if r.stderr else ''}")


def check_sensitive(root, extra_terms, errors, root_skips=None):
    # 앞뒤 공백과 BOM이 남으면 그 금지어는 조용히 한 번도 걸리지 않는다.
    terms = [t.strip().lstrip("\ufeff").strip().lower() for t in extra_terms]
    terms = [t for t in terms if t]
    hidden = {}  # 경로에 금지어가 든 파일. 보고에 그 이름을 다시 적지 않는다.
    for p in iter_workspace_files(root, root_skips):
        rel = p.relative_to(root)
        if any(t in rel.as_posix().lower() for t in terms):
            hidden[p] = f"<경로를 가린 파일 {len(hidden) + 1}>"
            errors.append(f"{hidden[p]}: 파일 경로에 금지어 포함")
    for p in iter_workspace_files(root, root_skips):
        rel = p.relative_to(root)
        shown = hidden.get(p, rel)
        if p.name in SKIP_NAMES:
            continue
        if not is_text_file(p):
            if p.suffix.lower() in TEXT_SUFFIXES:
                errors.append(f"{shown}: {UNSCANNED}")
            continue
        found = []  # 조각이 겹치므로 같은 발견은 파일당 한 번만 보고한다.

        def report(message):
            if message not in found:
                found.append(message)

        for text in iter_text_chunks(p):
            low = text.lower()
            for t in terms:
                if t in low:
                    report(f"{shown}: 금지어 포함")
            for kind, rx in SENSITIVE:
                # 실제 CVE/RHSA 값이 허용되는 자리: 평가 케이스 입력과 rhel-cve 스킬의 실사례·검사기 픽스처.
                if kind == "real-advisory-id" and ("eval_cases" in rel.parts or "rhel-cve" in rel.parts):
                    continue
                for m in rx.finditer(text):
                    val = m.group(0)
                    if kind == "ipv4" and (SAFE_IP.match(val) or any(int(x) > 255 for x in val.split("."))):
                        continue
                    if kind == "email" and SAFE_EMAIL.search(TRAILING_HANGUL.sub("", val)):
                        continue
                    report(f"{shown}: 민감 패턴({kind}) 의심")
                    break
            for kind, rx in SECRET_TOKEN_RX:
                if rx.search(text):
                    report(f"{shown}: 민감 패턴({kind}) 의심")
            if HARDCODED_CREDENTIAL.search(text) or UNQUOTED_CREDENTIAL.search(text):
                report(f"{shown}: 민감 패턴(hardcoded-credential) 의심")
        errors.extend(found)


def check_binary_formats(root, errors, root_skips=None):
    """확장자가 알려진 바이너리 형식인데 파일 머리말이 다르면 실패한다(암호화·손상된 파일)."""
    root = Path(root)
    for p in iter_workspace_files(root, root_skips):
        magics = FILE_MAGIC.get(p.suffix.lower())
        if not magics:
            continue
        try:
            with open(p, "rb") as handle:
                head = handle.read(8)
        except OSError:
            errors.append(f"{p.relative_to(root)}: 파일을 읽을 수 없음")
            continue
        if not any(head.startswith(magic) for magic in magics):
            errors.append(f"{p.relative_to(root)}: 확장자와 파일 형식이 다름(암호화되었거나 손상됨)")


def detect_license_ids(text):
    """이 저장소에서 쓰는 두 라이선스 본문만 식별한다. 모르는 본문은 분류하지 않는다."""
    ids = []
    if re.search(r"(?im)^\s*MIT License\b", text):
        ids.append("MIT")
    if re.search(r"(?i)Apache License[\s\S]{0,60}Version 2\.0", text):
        ids.append("Apache-2.0")
    return ids


def names_license(declared, license_id):
    return bool(re.search(rf"(?i)(?<![A-Za-z0-9.-]){re.escape(license_id)}(?![A-Za-z0-9.-])", declared))


def check_skill_content(root, plugin_dirs, errors):
    """배포되는 스킬 파일과 지침 파일의 숨은 문자·설치 파이프·주입 문구, 동봉 라이선스 표기를 확인한다."""
    root = Path(root)
    targets = [root / name for name in ("CLAUDE.md", "AGENTS.md") if (root / name).is_file()]
    for pdir in plugin_dirs:
        sdir = pdir / "skills"
        if not sdir.is_dir():
            continue
        for dp, dns, fns in os.walk(sdir):
            dns[:] = [d for d in dns if d not in SKIP_DIRS]
            targets.extend(Path(dp) / fn for fn in fns)
        for skill in sorted(p for p in sdir.iterdir() if p.is_dir()):
            md = skill / "SKILL.md"
            if not md.is_file():
                continue
            declared = (frontmatter(md.read_text(encoding="utf-8", errors="ignore")) or {}).get("license", "")
            # 배포 도구(package_skill.py·install_skills.py)와 같은 규칙을 쓴다. 그 도구는 스킬 폴더의
            # `LICENSE`만 읽고, license를 선언했는데 그 파일이 없으면 거부한다. 여기서 더 느슨하면
            # 저장소 검사는 통과하고 배포에서 실패한다.
            own = skill / "LICENSE"
            for other in ("LICENSE.txt", "LICENSE.md", "COPYING"):
                if (skill / other).exists():
                    errors.append(f"{md}: 스킬의 라이선스 본문은 파일 이름이 LICENSE여야 함({other}는 배포 도구가 읽지 않음)")
            if own.is_file():
                for found in detect_license_ids(own.read_text(encoding="utf-8", errors="ignore")):
                    if not names_license(declared, found):
                        errors.append(f"{md}: 동봉된 LICENSE의 {found}가 frontmatter license에 없음")
            elif declared:
                errors.append(f"{md}: license '{declared}'의 본문(LICENSE)이 스킬 폴더에 없음")
    for path in targets:
        if path.name in SKIP_NAMES:
            continue
        if not is_text_file(path):
            if path.suffix.lower() not in FILE_MAGIC:
                errors.append(f"{path.relative_to(root)}: {UNSCANNED}")
            continue
        found = []
        for index, text in enumerate(iter_text_chunks(path)):
            # 파일 맨 앞의 BOM은 편집기가 붙이는 표시이므로 허용한다. 본문 안의 것은 숨은 문자다.
            if index == 0 and text.startswith("\ufeff"):
                text = text[1:]
            if HIDDEN_CHARS.search(text):
                found.append(f"{path.relative_to(root)}: 숨은 문자 또는 방향 제어 문자")
            joined = re.sub(r"\\\r?\n", " ", text)  # 줄 끝 `\`로 나눈 명령은 이어서 본다.
            for why, rx in SKILL_REJECT:
                if rx.search(joined):
                    found.append(f"{path.relative_to(root)}: {why}{REJECT_HINT}")
        errors.extend(dict.fromkeys(found))


def check_license_copies(root, plugin_dirs, errors):
    """Check distribution copies, not ownership or third-party rights."""
    try:
        license_content = (root / "LICENSE").read_bytes()
        if not license_content.strip():
            raise ValueError("empty")
    except (OSError, ValueError):
        errors.append("LICENSE: root license missing or empty")
        return
    for plugin in plugin_dirs:
        try:
            copy = (plugin / "LICENSE").read_bytes()
        except OSError:
            errors.append(f"{plugin}: LICENSE missing")
            continue
        if copy != license_content:
            errors.append(f"{plugin}: LICENSE differs from root")


LICENSE_MENTIONS = {
    "Apache-2.0": re.compile(r"(?i)Apache(?:[ -]License)?,?[ -](?:Version )?2\.0"),
    "MIT": re.compile(r"(?<![A-Za-z0-9])MIT(?![A-Za-z0-9])"),
}
MANIFEST_FILES = ("plugin.json", ".claude-plugin/plugin.json", ".codex-plugin/plugin.json")


def check_license_declarations(root, plugin_dirs, errors):
    """루트 LICENSE 본문, 매니페스트의 license, README의 표기가 같은 라이선스를 가리키는지 본다.

    본문이 같은지는 check_license_copies가 본다. 여기서는 "무엇이라고 적었는가"만 대조한다. 본문은
    Apache-2.0인데 매니페스트나 README가 다른 이름을 적으면 받는 사람이 조건을 잘못 안다. 권리 보유나
    스킬별 예외의 타당성은 판정하지 않는다.
    """
    root = Path(root)
    try:
        found = detect_license_ids((root / "LICENSE").read_text(encoding="utf-8", errors="ignore"))
    except OSError:
        return
    if len(found) != 1:
        return
    expected = found[0]
    for plugin in plugin_dirs:
        for name in MANIFEST_FILES:
            path = plugin / name
            if not path.is_file():
                continue
            try:
                data = contract_json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError, RecursionError) as exc:
                # 중복 키는 마지막 값이 이겨 다른 license를 가릴 수 있다. 건너뛰지 않고 알린다.
                errors.append(f"{path.relative_to(root).as_posix()}: JSON을 읽을 수 없음 ({exc})")
                continue
            declared = data.get("license") if isinstance(data, dict) else None
            if declared is not None and declared != expected:
                errors.append(f"{path.relative_to(root).as_posix()}: license '{declared}'가 루트 LICENSE({expected})와 다름")
    for name in ("README.md", "README.en.md"):
        path = root / name
        if not path.is_file():
            continue
        if not LICENSE_MENTIONS[expected].search(path.read_text(encoding="utf-8", errors="ignore")):
            errors.append(f"{name}: 루트 LICENSE({expected})를 가리키는 표기가 없음")


def validate(root, extra_terms=()):
    root = Path(root)
    errors = []
    pins = read_json(root / "tests/eval_inputs.sha256.json", errors)
    if isinstance(pins, dict):
        try:
            actual = eval_inputs.inventory(root / "tests/eval_cases")
            for name in sorted(actual.keys() | pins.keys()):
                if name not in actual or pins.get(name) != actual[name]:
                    errors.append(f"평가 입력 기준 불일치: {name}")
        except (OSError, ValueError) as exc:
            errors.append(f"평가 입력을 확인할 수 없음: {exc}")
    else:
        errors.append("평가 입력 기준표가 필요합니다")
    plugin_dirs = check_manifests(root, errors)
    check_license_copies(root, plugin_dirs, errors)
    check_license_declarations(root, plugin_dirs, errors)
    check_skills(plugin_dirs, errors)
    # Git은 한 번만 부른다. 검사마다 부르면 느리고, 한 번이라도 실패하면 검사마다 대상이 달라진다.
    root_skips, skip_problem = workspace_skips(root)
    check_code(root, errors, root_skips)
    check_sensitive(root, extra_terms, errors, root_skips)
    check_skill_content(root, plugin_dirs, errors)
    check_binary_formats(root, errors, root_skips)
    if skip_problem and errors:
        errors.append(skip_problem)
    for term in filter(None, (t.strip().lstrip("\ufeff").strip() for t in extra_terms)):
        errors = [re.sub(re.escape(term), "<가림>", e, flags=re.I) for e in errors]
    return errors


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    ap.add_argument("--terms", help="금지어 목록 파일(로컬 전용)")
    args = ap.parse_args(argv)
    terms = []
    path = args.terms or os.environ.get("MYWAY_BANNED_TERMS_FILE")
    if path:
        try:
            terms = Path(path).read_text(encoding="utf-8-sig").splitlines()
        except (OSError, UnicodeError) as exc:
            print(f"FAIL 금지어 파일을 읽을 수 없음 ({type(exc).__name__})")
            return 1
    errors = validate(args.root, terms)
    if errors:
        print(f"FAIL {len(errors)}건")
        for e in errors:
            print(" -", e)
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""플랫폼(Claude Code·Codex·Grok Build) 설치 상태를 진단한다.

항목마다 발견 여부(found), 필요한 것(need), 해결 안내(hint)를 출력한다.
필수 항목이 하나라도 없으면 1로 종료한다. 마켓플레이스 플러그인으로 설치한 기록(Claude Code·Codex)이 있으면 스킬 설치로 본다.
`--platform all`(기본)에서는 CLI도 스킬도 없는 플랫폼을 '해당 없음'으로 건너뛰고, 플랫폼을 명시하면 엄격하게 본다.

사용: python3 scripts/doctor.py [--platform claude|codex|grok|all]
"""
import argparse
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from install_skills import SRC, TARGETS, local_skill_directories


@dataclass
class Check:
    name: str
    found: bool
    need: str
    hint: str


def plugin_installed(platform, base):
    """마켓플레이스 플러그인으로 설치돼 있는가(직접 설치 폴더가 없어도 스킬은 동작한다)."""
    try:
        if platform == "claude":
            record = base / ".claude" / "plugins" / "installed_plugins.json"
            return record.is_file() and "myway@" in record.read_text(encoding="utf-8", errors="replace")
        if platform == "codex":
            cache = base / ".codex" / "plugins" / "cache"
            return cache.is_dir() and any(cache.glob("*/myway"))
    except OSError:
        return False
    return False


def checks_for(platform, home=None, env=None):
    base = Path(home) if home else Path.home()
    commands = {"claude": "claude", "codex": "codex", "grok": "grok"}
    executable = shutil.which(commands[platform], path=(env or {}).get("PATH"))
    directory = base / Path(TARGETS[platform]).relative_to("~")
    expected = local_skill_directories(SRC)
    missing = [skill.name for skill in expected if not (directory / skill.name / "SKILL.md").is_file()]
    via_plugin = bool(missing) and plugin_installed(platform, base)
    return [
        Check(
            name=f"{platform} 실행 파일",
            found=executable is not None,
            need=f"{platform} CLI가 PATH에 있어야 합니다",
            hint=f"{platform} 설치 안내에 따라 설치하고 PATH를 확인합니다",
        ),
        Check(
            name=f"{platform} 스킬 설치",
            found=bool(expected) and (not missing or via_plugin),
            need=f"직접 설치 경로 {directory}에서 누락된 스킬: {', '.join(missing)} (플러그인 설치 기록도 없음)",
            hint="scripts/install_skills.py --target {0}로 설치합니다".format(platform),
        ),
    ]


def run(platforms, home=None, env=None, skip_absent=False):
    missing = []
    for name in platforms:
        results = checks_for(name, home, env)
        if skip_absent and not any(c.found for c in results):
            print(f"[해당 없음] {name}: CLI도 스킬도 발견되지 않아 이 PC에서 쓰지 않는 플랫폼으로 본다(명시하려면 --platform {name})")
            continue
        for check in results:
            state = "발견" if check.found else "없음"
            print(f"[{state}] {check.name}")
            if not check.found:
                print(f"  필요: {check.need}")
                print(f"  해결: {check.hint}")
                missing.append(check.name)
    if missing:
        print("진단 실패:", ", ".join(missing))
        return 1
    print("진단 통과: 발견된 플랫폼의 필수 항목이 모두 있다")
    return 0


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--platform", choices=[*TARGETS, "all"], default="all")
    a = ap.parse_args(argv)
    platforms = list(TARGETS) if a.platform == "all" else [a.platform]
    return run(platforms, skip_absent=(a.platform == "all"))


if __name__ == "__main__":
    sys.exit(main())

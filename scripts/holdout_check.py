#!/usr/bin/env python3
"""미노출(hold-out) 평가 세트의 분리 상태를 점검한다. 모델을 호출하지 않는다.

사용:
  holdout_check.py                  저장소의 개발용·미노출 분리 선언(tests/eval_split.json)을 점검한다
  holdout_check.py --dir DIR        DIR의 미노출 파일이 선언된 해시와 같은지, 저장소에 새어 나오지 않았는지 점검한다
  holdout_check.py --seal DIR       DIR의 파일마다 이름·sha256·사례 수를 출력한다(내용은 출력하지 않는다)

미노출 파일은 저장소 밖에 둔다. 저장소에는 파일 이름·sha256·사례 수만 선언한다. 이 도구는 파일이
독립된 사람이 썼는지, 스킬을 고치는 쪽이 읽지 않았는지는 확인하지 못한다. 그것은 운영 절차다.
"""
import argparse
import hashlib
import re
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import contract_json  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CASES_DIR = ROOT / "tests" / "eval_cases"
SPLIT = ROOT / "tests" / "eval_split.json"
KEYS = {"schema_version", "development", "not_cases", "holdout"}
HOLDOUT_KEYS = {"storage", "path_env", "status", "files"}


def sha256_text(path):
    # 저장소 해시 고정(eval_inputs.py)과 같게 줄바꿈을 정규화해 읽는다.
    return hashlib.sha256(Path(path).read_text(encoding="utf-8").encode("utf-8")).hexdigest()


def case_items(path):
    data = contract_json.loads(Path(path).read_text(encoding="utf-8"))
    items = data["cases"] if isinstance(data, dict) else data
    return [item for item in items if isinstance(item, dict) and "id" in item and "request" in item]


def load_split(path=SPLIT):
    return contract_json.loads(Path(path).read_text(encoding="utf-8"))


def check_split(split, cases_dir=CASES_DIR):
    """개발용 선언이 저장소의 사례 파일 전부를 덮는지, 미노출 선언이 형식에 맞는지 본다."""
    errors = []
    if not isinstance(split, dict) or set(split) != KEYS or type(split.get("schema_version")) is not int or split["schema_version"] != 1:
        return ["tests/eval_split.json의 키가 올바르지 않다"]
    holdout = split["holdout"]
    if not isinstance(holdout, dict) or set(holdout) != HOLDOUT_KEYS:
        return ["holdout 선언의 키가 올바르지 않다"]
    present = {path.name for path in Path(cases_dir).iterdir() if path.is_file()}
    declared = set(split["development"]) | set(split["not_cases"])
    for name in sorted(present - declared):
        errors.append(f"선언되지 않은 평가 파일: {name} (development 또는 not_cases에 적는다)")
    for name in sorted(declared - present):
        errors.append(f"선언만 있고 파일이 없다: {name}")
    if set(split["development"]) & set(split["not_cases"]):
        errors.append("development와 not_cases에 같은 파일이 있다")
    names = [entry.get("name") for entry in holdout["files"] if isinstance(entry, dict)]
    if len(names) != len(holdout["files"]) or len(set(names)) != len(names):
        errors.append("holdout.files의 항목 형식이나 이름이 올바르지 않다")
    for entry in holdout["files"]:
        if not isinstance(entry, dict) or set(entry) != {"name", "sha256", "cases"}:
            errors.append("holdout.files 항목은 name·sha256·cases만 가진다")
            continue
        if not (isinstance(entry["name"], str) and re.fullmatch(r"[\w.-]+\.json", entry["name"])):
            errors.append(f"파일 이름 형식 오류: {entry['name']}")
        elif entry["name"] in present or entry["name"] in declared:
            errors.append(f"미노출 파일이 저장소 사례 폴더에 있다: {entry['name']}")
        if not (isinstance(entry["sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", entry["sha256"])):
            errors.append(f"sha256 형식 오류: {entry['name']}")
        if type(entry["cases"]) is not int or entry["cases"] <= 0:
            errors.append(f"사례 수 형식 오류: {entry['name']}")
    if holdout["files"] and holdout["status"] != "SEALED":
        errors.append("파일이 선언됐는데 status가 SEALED가 아니다")
    if not holdout["files"] and holdout["status"] != "NOT AUTHORED":
        errors.append("파일이 없는데 status가 NOT AUTHORED가 아니다")
    return errors


def leaked(directory, cases_dir=CASES_DIR, split=None):
    """미노출 사례의 id나 요청문이 저장소 사례 파일에 있으면 (파일, id)를 돌려준다."""
    secret_ids, secret_requests = set(), set()
    for path in sorted(Path(directory).glob("*.json")):
        for item in case_items(path):
            secret_ids.add(item["id"])
            secret_requests.add(item["request"].strip())
    found = []
    for path in sorted(Path(cases_dir).glob("*.json")):
        try:
            items = case_items(path)
        except (ValueError, KeyError, TypeError):
            continue
        for item in items:
            if item["id"] in secret_ids or item["request"].strip() in secret_requests:
                found.append((path.name, item["id"]))
    return found


def verify_dir(directory, split, cases_dir=CASES_DIR):
    """DIR의 미노출 파일이 선언과 정확히 같은지, 저장소로 새지 않았는지 본다."""
    errors = []
    directory = Path(directory)
    declared = {entry["name"]: entry for entry in split["holdout"]["files"]}
    if not declared:
        return ["선언된 미노출 파일이 없다(status: NOT AUTHORED). 확인할 대상이 없다"]
    actual = {path.name for path in directory.glob("*.json")}
    for name in sorted(declared.keys() - actual):
        errors.append(f"선언된 미노출 파일이 없다: {name}")
    for name in sorted(actual - declared.keys()):
        errors.append(f"선언되지 않은 미노출 파일: {name}")
    for name in sorted(declared.keys() & actual):
        path = directory / name
        if sha256_text(path) != declared[name]["sha256"]:
            errors.append(f"해시가 선언과 다르다: {name}")
        elif len(case_items(path)) != declared[name]["cases"]:
            errors.append(f"사례 수가 선언과 다르다: {name}")
    for file_name, case_id in leaked(directory, cases_dir):
        errors.append(f"미노출 사례가 저장소에 있다: {file_name}의 {case_id}")
    try:
        directory.resolve().relative_to(ROOT)
        errors.append("미노출 폴더가 저장소 안에 있다")
    except ValueError:
        pass
    return errors


def seal(directory):
    return [{"name": path.name, "sha256": sha256_text(path), "cases": len(case_items(path))}
            for path in sorted(Path(directory).glob("*.json"))]


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dir")
    parser.add_argument("--seal")
    args = parser.parse_args(argv)
    if args.seal:
        print(json.dumps(seal(args.seal), ensure_ascii=False, indent=2))
        return 0
    try:
        split = load_split()
    except (OSError, ValueError) as error:
        print(f"오류: {error}", file=sys.stderr)
        return 2
    errors = check_split(split)
    if args.dir:
        errors += verify_dir(args.dir, split)
    for error in errors:
        print(" -", error)
    if errors:
        print(f"실패 {len(errors)}건")
        return 1
    status = split["holdout"]["status"]
    print(f"PASS (미노출 세트: {status}, 파일 {len(split['holdout']['files'])}개)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

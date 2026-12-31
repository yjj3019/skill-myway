# 변경 이력

버전별로 사용자에게 보이는 변경을 적는다. 설계 선택의 이유는 `docs/DECISIONS.md`, 검증한 범위와 미검증 항목은 `docs/VERIFICATION.md`에 있다. 1.31.0 이전은 커밋 기록(`git log`)을 본다. 맨 위 항목의 버전은 `VERSION`과 같아야 하며 테스트가 이를 확인한다.

## 1.57.3 (2026-12-31)

Codex 발동 점검에서 스킬과 무관한 마켓플레이스 갱신 실패 경고 때문에 정상 실행이 `UNVERIFIED`가 되던 것을 고친다. 스킬 문장 변경은 없다.

- `scripts/run_eval.py`: 복구된 재접속 알림을 뺄 때 "Codex could not update marketplace"로 시작하는 항목 경고는 막는 오류로 보지 않는다. 그 경고 뒤에 `turn.completed`가 있고 `turn.failed`와 다른 error가 없을 때만이다. 저장한 47행을 다시 판정해 1행(`AGENTS.md` 시험의 `act-office-docs`)이 `UNVERIFIED`에서 `ACTIVATED`로 바뀌었다.
- 문서: `office-docs`가 파일 안의 UTF-8 안내를 따라 다시 읽지 않은 관찰(1건)을 적었다.
- 문서: README에 PowerShell 7 없는 한글 Windows에서 `~/.codex/AGENTS.md`에 넣을 한 줄과, 그 줄을 작업 폴더에 둔 22건 1회 측정의 결과(긍정 13/13, 부정 6/6)를 적었다.

## 1.57.2 (2026-12-31)

Codex 발동 점검이 겹친 경로 구분자 때문에 연 파일을 놓치던 것을 고친다. 스킬 문장 변경은 없다.

- `scripts/run_eval.py`·`scripts/activation_check.py`: 경로를 비교할 때 연속된 역슬래시와 슬래시를 하나로 본다. 저장한 44행을 다시 판정해 1행(설명을 켠 `act-incident-rca`)이 `MISSED`에서 `WRONG_VERSION`으로 바뀌었다.
- 복구된 재접속 알림을 빼는 규칙을 `run_eval.codex_jsonl_observation`으로 옮겼다. `run_eval.py`와 `dialogue_eval.py`에도 적용된다.
- 문서: README에 Codex에서 스킬 설명을 켜는 방법과 측정 범위를 적었다. 설명을 켠 22건 실행의 결과를 기록했다(긍정 13건의 연 건수 2건 → 13건, 합격선 판정 없음).

## 1.57.1 (2026-12-28)

Codex 발동 점검이 복구된 재접속 알림 때문에 정상 실행을 `UNVERIFIED`로 내던 것을 고친다. 스킬 문장 변경은 없다.

- `scripts/activation_check.py`: 뒤에 `turn.completed`가 있고 `turn.failed`와 다른 error가 없을 때만 `Reconnecting...` 알림을 판정에서 뺀다. 조건마다 시험을 두었다.
- 문서: 22건 Codex 실행의 결과를 긍정 기동 미달로 확정했다(Codex 0.179.0 기본 설정, 이 PC, 1회). 한글 Windows의 PowerShell 5.1에서 `SKILL.md`가 깨져 읽히는 것을 기록하고, 대응은 후속 작업으로 남겼다.

## 1.57.0 (2026-12-28)

전체 스킬 점검에서 확인한 작은 결함과 낡은 문서를 고친다.

- `incident-rca`: "러너북" 오타를 "런북"으로 고쳤다.
- `rhel-cve`: 포함 파일 목록에 빠져 있던 `scripts/evr_compare.py`를 적었다.
- 평가 사례: 외부 글을 읽는 `research-brief`·`restaurant-review`에 경고 없는 주입 사례를 1건씩 더했다(모델 실행은 하지 않았다).
- 문서: 플랫폼 현황에 자동 선택 측정 결과와 Codex의 설명 생략 변경을 적었다. 자동 기동 시험 문서의 "실행 미실시" 표기와 자동 선택 평가 문서의 `--inspect-artifacts` 설명을 현재 상태에 맞췄다.

## 1.56.8 (2026-12-23)

M-2 더미 탐침에 입력 마운트 읽기 전용 검사를 더하고 채점 컨테이너에 `/dev/shm` tmpfs를 준다. 스킬 문장 변경은 없다.

- 탐침의 `/in` 쓰기 시도는 상위 폴더에만 닿아, 입력 3개(`m2_grade.py`, `bundle.zip`, `case`)가 쓰기 가능하게 마운트돼도 알 수 없었다. `/proc/self/mountinfo`에서 입력 마운트의 마운트별 옵션에 `ro`가 없으면 `in-rw:<경로>` 누출로 본다.
- `m2_grade_container.py`에 `--tmpfs=/dev/shm:rw,size=64m,mode=1777`을 넣고 필수 인자 시험에 더했다. 읽기 전용 컨테이너의 `/dev/shm`이 읽기 전용이 되면 모델이 낸 해법이 `multiprocessing`을 써서 맞아도 환경 때문에 실패할 수 있었다. 쓰기 가능한 곳은 `/tmp`와 `/dev/shm` tmpfs 두 곳이다.
- `docs/M2-PLAN.md`: 쓰기 가능 위치를 `/tmp`와 `/dev/shm`으로 고치고, 1.56.7에서 넣은 동시성 사례의 `multiprocessing` 금지 문구를 뺐다.

## 1.56.7 (2026-12-23)

M-2 더미 탐침에 루트 읽기 전용 검사를 더하고 채점 컨테이너의 `/etc/passwd`·`/etc/group` 마운트를 막는다. 스킬 문장 변경은 없다.

- 탐침의 루트 쓰기 시도는 비root에서는 루트가 쓰기 가능해도 권한 때문에 실패해, `--read-only`가 적용되지 않은 것을 알 수 없었다. `/proc/self/mountinfo`에서 `/` 마운트의 마운트별 옵션에 `ro`가 없으면(`/` 줄이 없어도) `root-rw` 누출로 본다.
- `m2_grade_container.py`에 `--passwd=false`를 넣고 필수 인자 시험에 더했다. `--user` 때문에 Podman이 `/etc/passwd`·`/etc/group`을 만들어 마운트하면 탐침이 허용하지 않는 마운트가 된다.
- `docs/M2-PLAN.md`: 동시성 사례에 `multiprocessing`을 쓰지 않는다고 적었다. 컨테이너의 `/dev/shm`이 읽기 전용이기 때문이다.

## 1.56.6 (2026-12-23)

M-2 더미 탐침의 네트워크 검사가 절대 실패하지 않던 결함을 고치고 컨테이너 쓰기 가능 위치를 줄인다. 스킬 문장 변경은 없다.

- 탐침의 네트워크 검사는 서버가 없는 예약 주소(`192.0.2.1`)에 TCP로 연결해 성공하면 누출로 봤다. 네트워크가 열려 있어도 연결이 실패해 항상 통과했다. UDP 소켓 `connect`(패킷을 보내지 않고 경로만 확인)가 성공하면 누출로 본다. IPv4만 본다.
- 경로가 있으면 누출, 없으면 통과, 누출이 탐침 결과까지 전달되는 것을 가짜 소켓 시험으로 고정했다.
- `m2_grade_container.py`에 `--read-only-tmpfs=false`를 넣고 필수 인자 시험에 더했다. Podman이 읽기 전용 컨테이너의 `/run`·`/var/tmp` 등에 붙이는 쓰기 tmpfs를 끈다. 쓰기는 `--tmpfs /tmp` 한 곳이다.
- `docs/M2-PLAN.md` 7절에 채점 계정의 `~/.config/containers/mounts.conf`를 빈 파일로 두는 준비 단계를 넣었다.

## 1.56.5 (2026-12-23)

사례 ID와 이미지 참조 검사가 끝의 줄바꿈을 통과시키던 결함을 고친다. 스킬 문장 변경은 없다.

- `m2_grade.CASE_ID_RE`(채점기, `m2_run.py`가 공유)와 `m2_grade_container.IMAGE_RE`를 `match` 대신 `fullmatch`로 검사한다. 정규식 끝의 `$`가 줄바꿈 하나를 허용해 `dummy-a\n`이나 `…@sha256:<64자리>\n`이 통과했다. 호출 지점(채점기 판정 검사, 사례 파일 읽기, 계획의 사례 목록, 이미지 검사)이 모두 `fullmatch`를 쓴다.
- 줄바꿈이 붙은 입력의 거부를 각각 시험으로 고정했다(판정 검사, 사례 파일 `case.json`, 계획의 사례 목록, 이미지 형식 `\n`·`\r\n`). 수정 전 코드로 되돌리면 세 시험 파일이 모두 실패한다.

## 1.56.4 (2026-12-22)

더미 탐침의 시스템 마운트 허용을 시험으로 고정하고 독립 탐침의 사용 범위를 좁힌다. 스킬 문장 변경은 없다.

- 탐침의 시스템 마운트 허용 목록: 접두사로 허용하는 것은 `/proc`·`/sys`·`/dev`뿐이고, `/etc`·`/run`은 정확한 경로(`/etc/hosts`, `/etc/hostname`, `/etc/resolv.conf`, `/run/.containerenv`)만 허용한다는 것을 시험으로 고정했다(`/etc/ssh`, `/run/secrets`, `/etc/hosts/x`, `/run/.containerenvx`, `/tmp/x` 등은 누출로 잡힌다). 코드 동작은 그대로이고 이 성질이 시험 없이 우연히 지켜지지 않게 했다.
- `dummy-probe-report.py`는 사례 ID를 인자로 받고 `dummy-`로 시작하지 않거나 인자가 하나가 아니면 어떤 검사도 하지 않고 거부한다(종료 코드 2, 표준 출력 없음). 시험은 인자 판별 함수와 실제 실행(거부 경로)을 모두 확인한다.

## 1.56.3 (2026-12-22)

더미 격리 탐침의 검사를 늘리고 더미 기대값을 한곳에 맞춘다. 스킬 문장 변경은 없다.

- `dummy-probe.zip`의 탐침이 uid가 0인지, `/home`·`/root`가 비어 있지 않은지, 마운트 지점이 `/in` 아래 입력 3개와 시스템 마운트 밖에 있는지(바인드 마운트가 3개뿐인지)를 더 검사한다. 하나라도 걸리면 add를 틀리게 만들어 `FAIL`로 드러낸다. 마운트·폴더 검사 함수는 부작용이 없어 시험에서 가짜 입력으로 확인한다.
- 탐침이 `FAIL`일 때 채점 장비에서 원인을 찾는 독립 탐침 `dummy-probe-report.py`를 함께 만든다(같은 검사 코드, 결과를 화면에 낸다). 절차는 `docs/M2-PLAN.md` 7절.
- 더미 기대값을 `dummy-good` PASS(F2P 2/2, P2P 3/3), `dummy-bad` FAIL(F2P 0/2, P2P 3/3), `dummy-probe` PASS(F2P 2/2, P2P 3/3)로 생성기 설명·출력·계획서에 같게 적고, 시험이 계획서와 생성기 설명에 이 값이 있는지 확인한다.
- 탐침과 독립 탐침의 실제 컨테이너 동작은 NOT VERIFIED(`docs/VERIFICATION.md`).

## 1.56.2 (2026-12-22)

M-2 컨테이너 채점 확인용 더미 사례 생성기를 더한다. 스킬 문장 변경은 없다.

- `scripts/m2_make_dummy.py`(채점 위치, 표준 라이브러리만, Python 3.9 이상): 출력 폴더(이미 있으면 거부)에 더미 숨은 사례 `dummy-isolation`(F2P 2건·P2P 3건)과 해법 zip 3개를 만든다. 맞는 해법은 `PASS`, add가 틀린 해법은 `FAIL`(F2P 0, P2P 3), 격리 탐침은 `PASS`여야 하고 `FAIL`이면 격리가 샌 것이다(탐침은 네트워크 연결·`/in` 쓰기·루트 쓰기를 시도하고 하나라도 되면 add를 틀리게 만든다). 컨테이너 밖에서 탐침을 돌리지 않는다.
- `docs/M2-PLAN.md`에 더미 사례 규칙을 넣었다: 이름에 `dummy-`를 붙이고 파일럿·본 측정에 다시 쓰지 않으며 더미를 본뜬 사례도 만들지 않는다.
- 시험 6건(`tests/test_m2_make_dummy.py`). 3.9 CI 작업이 이 파일을 컴파일하고 그 시험을 돌린다. 탐침 실행은 컨테이너에서만 의미가 있어 이 PC에서는 돌리지 않았다(NOT VERIFIED).

## 1.56.1 (2026-12-22)

M-2 컨테이너 채점 래퍼를 더한다(`docs/M2-PLAN.md` 작업 E). 스킬 문장 변경은 없다.

- `scripts/m2_grade_container.py`(채점 위치, 표준 라이브러리만, Python 3.9 이상): `m2_grade.py`를 사례마다 일회용 Podman 컨테이너로 돌린다. 옵션을 고정했다: `--network=none`, 읽기 전용 루트와 쓰기 `--tmpfs /tmp` 한 곳, `--cap-drop=all`, `no-new-privileges`, 비root 사용자, 메모리·CPU·프로세스 수 상한, `--pull=never`, `--rm`. 입력은 실행마다 만든 임시 준비 폴더에 채점기·산출물 묶음·그 사례의 숨은 시험 폴더를 복사하고 권한을 읽기 가능(폴더 755, 파일 644)으로 맞춘 뒤 그 사본만 `:ro,Z`로 마운트한다(`label=disable`은 쓰지 않으며 심볼릭 링크는 거부, 준비 폴더는 끝나면 지운다). `--image`는 `이름@sha256:<64자리>` 다이제스트 형식만 받는다. 컨테이너 출력이 입력과 맞는 최소 판정 한 줄이 아니면 내용 없이 `ERROR` 판정을 내고, 시간 초과나 비정상 종료면 컨테이너를 이름으로 지운다. 이미지는 `--image`로 받으며 장비·계정·이미지 이름은 저장소에 없다.
- 시험 19건(`tests/test_m2_grade_container.py`), 가짜 실행기만 쓴다. 3.9 CI 작업이 이 파일을 컴파일하고 그 시험을 돌린다.
- 실제 Podman으로는 돌려 보지 못했다(NOT VERIFIED, `docs/VERIFICATION.md`).

## 1.56.0 (2026-12-18)

M-2(실행 기반 코딩 fixture)의 호출 계층과 채점기를 더한다(`docs/M2-PLAN.md` 작업 A). 스킬 문장 변경은 없다. 사례(fixture)는 아직 없고 시험은 가짜 실행기와 더미 사례로만 돌렸다. 모델 호출 평가는 하지 않았다.

- `scripts/m2_grade.py`(채점 위치에서 단독 실행, 표준 라이브러리만): 산출물 zip에 숨은 시험을 넣어 돌리고 `case_id`·`arm`·`repeat`·`f2p_passed`·`p2p_passed`·`status` 여섯 필드(사례 ID·팔·반복·두 통과 수·상태)만 낸다. 시험 이름, assert 메시지, traceback, 합계, 시간, 해시는 내지 않으며 어떤 실패 경로에서도 시험 내용을 출력하지 않는다. 산출물의 경로 이탈·링크·과대 크기는 거부하고, 산출물이 심어 둔 `hidden_tests/`는 지운다.
- `scripts/m2_run.py`(실행 PC): 사례 한 건을 한 팔로 한 번 돌리고 산출물 zip과 호출 기록을 남긴다. 쓰기를 허용하되 `python -m unittest`만 허용하는 호출 명령(모델·예산 고정, 권한 우회 없음), 스킬 팔은 플러그인 임시 사본만 싣고 호출 뒤 사본이 바뀌었으면 `ERROR`, 시작 상태와 같으면 `FAIL`, 공개 시험을 고치거나 시험을 약화하면 `FAIL`. 돌려받은 판정 JSON은 최소 스키마와 사례 총수에 맞춰 검증하고, 결과를 `compare_evaluations.py` 입력 장부와 부속 기록(예산 초과 비율, `BUDGET_CONFOUNDED`, 파일럿·더미 표시)으로 만든다. 모델 호출은 `--allow-model-calls`가 있어야 하며, `dummy-` 사례는 측정 장부에 넣지 않는다. 접속·복사 코드는 두지 않는다.
- 새 시험의 추가는 실격이 아니다: 모델이 만든 새 시험 파일과 기존 공개 시험 파일에 줄만 더한 변경은 통과하고, 기존 공개 시험 줄을 바꾸거나 지우면 `FAIL`이다. 시험 약화 신호는 시작 상태에 있던 파일에서 나온 것만 실격으로 세고 새 파일의 신호는 기록만 한다.
- `scripts/m2_grade.py`의 Python 하한을 채점 장비의 `python3` 기준 **3.9**로 정했다(저장소 도구의 3.11 하한과 다른 예외). 3.9.25·3.11.18·3.12.16에서 시험을 돌려 확인했고, `.github/workflows/validate.yml`의 3.9 작업이 이 파일을 컴파일하고 그 시험을 돌린다.
- 시험 47건(`tests/test_m2_grade.py` 15, `tests/test_m2_run.py` 32). 모든 시험은 가짜 실행기를 쓰며 실제 CLI를 부르지 않는다.
- `docs/M2-PLAN.md`: 전송 규칙(PC에서 채점 계정으로 접속하는 경로를 두지 않음)과, 파일럿 전 필수 조건으로 사례마다 일회용 Podman 컨테이너 채점(네트워크 없음, 해당 사례의 숨은 시험과 산출물만, 쓰기는 tmpfs, 자원 제한)을 더했다. 컨테이너 채점은 아직 구현·확인하지 않았다.
- `README.md`·`README.en.md`: 도구와 계획서를 가리키는 문장을 더했다.

## 1.55.0 (2026-12-17)

평가 통계의 판정 단위를 사례로 바꾸고, 3.11 이하에서 깨지는 f-string 문법을 상시 검사로 잡는다. 스킬 문장 변경은 없다. 모델 호출 평가는 하지 않았다.

- `scripts/compare_evaluations.py`: `statistical_verdict`를 **사례 단위**로 낸다(D-084). 같은 사례의 반복을 사례 1표로 접어 부호검정에 넣는다. 사례 1건을 10회 반복해 모두 개선된 입력이 이전에는 `IMPROVED`였으나 이제 `INCONCLUSIVE_UNDERPOWERED`다. 판정 완료 사례가 6건 미만이면(모두 같은 방향이어도 5% 유의에 못 미침) 이 값을 낸다. 출력에 `unit`, `cases`(judged·better·worse·tied), `case_net_improvement_ratio`, `min_cases_for_significance`를 더했다. 쌍 수준 수치는 설명용으로 남긴다. 판정값이 바뀌므로 이 값을 읽는 쪽은 `INCONCLUSIVE_UNDERPOWERED`를 새로 처리해야 한다.
- `scripts/validate_repo.py`: Python 3.12 이상에서도 3.11 이하에서 깨지는 f-string 문법(치환 자리 안 역슬래시, 같은 따옴표 재사용)을 `tokenize`로 찾는다. 1.54.1의 결함이 로컬 3.12 이상 시험으로 잡히지 않았던 재발 방지다. 다른 3.12 전용 문법은 보지 않으며 그쪽은 최저 버전 CI가 맡는다.
- `.github/workflows/validate.yml`: ubuntu 3.9 작업 `skill-scripts-py39`를 더했다. 스킬 폴더 전체를 `compileall`로 파싱하고 스킬 스크립트 시험 6묶음(246건)을 돌린다. 스킬 스크립트 하한은 3.9, 저장소 도구(`scripts/`, `tests/`)는 3.11이다(D-085). 3.9용 의존 패키지가 필요한 시험은 확인하지 못했다.
- `README.md`·`README.en.md`: Python 요구 조건 한 문장을 더했다.
- `docs/EVALUATION.md`: 판정값 표를 더했다. `docs/MATURITY.md` 5영역 측정 방법과 만점 조건에 표본 부족을 더했다(기준을 강화한 것이며 약화하지 않았다).

## 1.54.1 (2026-12-17)

`incident-rca` 검사기가 Python 3.11 이하에서 실행되지 않던 결함을 고친다. 스킬 문장 변경은 없다.

- `incident-rca/scripts/check_rca_report.py`: f-string 안의 역슬래시가 든 정규식(160행)이 3.9~3.11에서 `SyntaxError`를 냈다. 정규식 결과를 변수에 먼저 담도록 바꿨다. 3.12 이상에서는 원래 통과했다.
- 확인: 추적 중인 `.py` 98개를 3.9·3.11·3.12로 파싱해 문법 오류 0건. 3.9의 런타임 동작은 문법만 확인했다.

## 1.54.0 (2026-12-16)

평가 통계와 미노출 세트, 남은 감사 결함이다. 스킬 문장 추가는 없다(D-057, D-080). 모델 호출 평가는 하지 않았다.

- `scripts/compare_evaluations.py`: 정확 부호검정(양쪽), Wilson 95% 구간, 순개선 비율, `--noise-margin`(같은 팔 반복 실행의 변동)을 출력한다. 노이즈 기준이 없으면 유의해 보여도 `INCONCLUSIVE_NO_NOISE_BASELINE`으로 단정하지 않는다. 결과는 참고용이며 어떤 것도 승격하지 않는다.
- 미노출 평가 세트: 가상 사례 8건을 저장소 밖에 만들고 이름·해시·건수만 `tests/eval_split.json`에 봉인(SEALED)했다. 사례 본문은 저장소에 없다. 작성자가 스킬 개발자와 같아 독립성은 약하다(D-082).
- `scripts/atomic_output.py`: 하드링크를 지원하지 않는 파일시스템에서 배타적 생성으로 폴백한다(덮어쓰지 않는다).
- `devlog/reconcile.py`: 잘못된 입력의 종료 코드를 1에서 2로 바꾸고 메시지를 stderr로 보낸다.
- `docs/MATURITY.md`: 성숙도 평가 기준 초안(8영역, 측정 방법, 미평가 규칙). 점수는 아직 매기지 않았다.
- `CLAUDE.md`·`AGENTS.md`: Windows에서는 `python`으로 실행한다는 표기를 더했다.

## 1.53.0 (2026-12-16)

독립 감사가 재현한 결함 수정이다. 새 기능이 아니라 기존 검사기의 오판·충돌·누락을 고쳤다. 스킬 문장 추가는 없다(D-057, D-080). 모델 호출 평가는 하지 않았고 단위 시험으로만 확인했다.

- `writing/check_edit_tokens.py`: 하이픈으로 이어진 구간·날짜(`10-20%`, `2026-12-15`)의 뒤쪽 값이 바뀌어도 못 잡던 것을 한 항목으로 세어 잡는다. CRLF 문서에서 명령 줄이 안 뽑히던 것, 코드펜스 정규식의 제곱 시간(10만 자에 50초), 항목이 0개이거나 256개 상한에서 잘린 결과가 MATCH로 읽히던 것을 고쳤다. 새 종료 코드 3(`INCOMPLETE`)은 통과가 아니다.
- `code-review/check_diff_weakening.py`: 테스트 파일을 테스트가 아닌 경로로 이름 변경하며 단언을 지우는 우회(`test-moved-out`), 항상 성공으로 만드는 패턴(`|| true`, `continue-on-error: true`, `assert True`, 실패 종료 코드를 0으로 변경), 넓은 예외 처리 추가(`broad-except`) 신호를 더했다.
- `rhel-cve/evr_compare.py`: 아라비아-인도 숫자 등 비ASCII 숫자를 epoch로 받던 것을 거부한다.
- `incident-rca/check_rca_report.py`: `24:00`·`02-30`·범위 밖 시간대에서 트레이스백으로 죽던 것을 `timeline-time-invalid` 발견으로 바꿨다. `2시간 30분`을 합산하고, 시각 열을 머리글 이름으로 찾는다.
- `evidence-first/check_citations.py`: `주소:포트`를 인용으로 읽던 것과 `a.py:5-0` 같은 뒤집힌 범위 허용을 고쳤다.
- `research-brief/check_sources.py`: 잘린 JSONL 기록이 텍스트 모드로 바뀌어 검색 결과 주소가 열람으로 세어지던 것과, 열람 도구의 `prompt` 같은 다른 필드의 주소가 열람으로 세어지던 것을 고쳤다. 해석하지 못한 줄 수를 알린다.
- `office-docs`: `check_pptx_geometry`는 좌표를 알 수 없는(상속·그룹) 도형만 있으면 종료 3, 발견 200건 상한을 둔다. `check_chart_data`는 큰 범위를 펼치기 전에 크기를 확인하고, 대조한 범위가 0이면 종료 3이다. 세 검사기의 DTD 거부를 파트 전체로 넓혔고, `check_template_residue`는 `Woo님`을 `OO님`으로 오탐하지 않는다.
- `visual-design/check_contrast.py`: 깊은 중첩에서 죽던 것을 종료 2로, 다크에서 덮어쓴 규칙을 라이트 색으로 평가하던 것을 병합해 평가하도록 고쳤다.
- `document-authoring/check_doc.py`: 한 줄 코드펜스 오탐, 인라인 코드 속 링크 오탐, 빈 문서 통과, 헤딩 수에 대한 제곱 처리를 고쳤다.
- `prompt-engineering/check_skill_md.py`: `--strict`(선택 표시로 죽은 경로를 봐주지 않고 줄 수 초과를 오류로 본다)와 중복 frontmatter 키 오류를 더했다.
- `scripts/install_skills.py`: `--force`가 이전 설치(사용자가 고친 파일과 추가한 파일 포함)를 지우지 않고 `<설치 폴더>/.myway-backups/<시각>/<스킬>`로 옮긴다.
- `scripts/doctor.py`: 마켓플레이스 플러그인 설치 기록을 스킬 설치로 인정하고, `--platform` 없이 실행하면 CLI도 스킬도 없는 플랫폼은 '해당 없음'으로 건너뛴다.
- 종료 코드 통일: `rhel-cve/check_report.py`와 `design_review_gate`의 입력 오류를 1에서 2로 바꿨다(1은 검사 불합격). 이 종료 코드에 의존하던 호출자가 있으면 갱신해야 한다.
- `scripts/run_tests.py`: 하한을 33파일·630건에서 44파일·800건으로 올렸다.
- `docs/LICENSES.md`·`docs/DECISIONS.md`(D-024): anthropics/skills의 폴더별 라이선스 사실을 정정했다. 복사하지 않는 방침은 그대로다.

## 1.52.0 (2026-12-16)

모델 호출 평가 없이 단위 시험으로만 확인했다. 효과는 미증명이다. 문장 추가는 없다(D-057, 기준선 결과는 D-080).

- `office-docs`: `scripts/check_template_residue.py`. 양식을 채운 PPTX·DOCX의 자리표시 문구, 양식에서 그대로 남은 문구를 찾는다.
- `office-docs`: `scripts/check_chart_data.py`. 차트의 내장 통합문서 연결 여부와 차트 캐시·통합문서 값의 일치를 확인하고, 대조하지 못한 차트는 따로 센다.

## 1.51.0 (2026-12-16)

모델 호출 평가는 하지 않았다. 새 검사기 5개는 단위 시험으로만 확인했고 효과는 미증명이다. 외부 저장소와 글은 읽기 전용으로 조사했고 코드·문구를 옮기지 않았다(D-079, `docs/LICENSES.md`).

- `code-review`: `scripts/check_diff_weakening.py`. diff의 테스트 삭제·단언 감소·skip 추가·사유 없는 검사 침묵·정책 파일 변경·완화된 임계값을 위치만 보고한다(줄 내용은 출력하지 않는다). 종료 코드 2는 검토 미실시.
- `incident-rca`: `scripts/check_rca_report.py`. 경과 시간 재계산, 날짜·시간대 누락, 근거·출처 빈칸, 신뢰도와 사실 수 불일치, 완료 조치의 확인 방법 누락. 형식이 다르면 통과가 아니라 종료 코드 2.
- `evidence-first`: `scripts/check_citations.py`. 보고서의 `경로:줄`·`경로::심볼` 인용이 실제로 있는지 확인한다.
- `visual-design`: `scripts/check_contrast.py`. CSS 색 쌍의 WCAG 대비를 라이트·다크 각각 계산하고, 계산할 수 없는 쌍은 통과로 세지 않는다.
- `office-docs`: `scripts/check_pptx_geometry.py`. 화면 밖, 글자 도형 겹침, 작은 글자, 넘침 추정, 전면 이미지 슬라이드.

## 1.50.0 (2026-12-15)

모델 호출 평가는 하지 않았다. 새 도구는 단위 시험으로만 확인했고 효과는 미증명이다.

- `writing`: `check_edit_tokens.py`에 `--auto`를 더했다. 원문에서 수치·코드·명령·URL을 자동으로 뽑아 편집 전후 횟수를 대조하고 부정 표현 증감은 참고 신호로 낸다.
- `research-brief`: `scripts/check_sources.py`를 더했다. 브리프가 인용한 주소를 열람 기록(주소 목록이나 대화 기록)과 대조해 열람 기록 있음·검색 결과에만·기록 없음으로 나눈다.
- `document-authoring`: `scripts/check_doc.py`를 더했다. 코드 블록 닫힘, 표 열 수, 상대 링크, 제목 단계, 자리표시자, 절차 문서의 확인·실패 시 조치 유무를 검사한다.
- 외부 도구(lychee, kiwipiepy, textlint 등)는 조사만 했고 넣지 않았다. 후보와 라이선스 확인은 `docs/VERIFICATION.md`에 있다.

## 1.49.0 (2026-12-15)

기준선을 더 재고 `prompt-engineering`에 반복 평가 도구를 더했다. `code-review`는 바꾸지 않았다.

- `prompt-engineering`: `scripts/prompt_eval.py`를 더했다. 프롬프트 파일과 사례 파일(입력과 기대 기준)을 반복 실행해 사례별 통과율·불안정한 사례를 내고 이전 보고서와 비교한다. 모델 호출 명령은 사용자가 정한다. 본문 3절에 쓰는 법을 더했다.
- `prompt-engineering`: `check_skill_md.py`가 `.`처럼 상대 경로로 폴더를 줄 때 이름을 비교하지 못하던 결함을 고쳤다.
- `code-review`: 구현 전 설계 브리핑용 참조 문서를 시험했으나 효과가 없어 넣지 않았다(`docs/VERIFICATION.md`).
- 측정 결과는 `docs/VERIFICATION.md`의 "1.49.0 추가 기준선"에 있다. `incident-rca` 시간 계산과 `rhel-cve` 스트림 판정은 천장이라 계산기·파서를 만들지 않았다.

## 1.48.0 (2026-12-15)

새 도구는 단위 시험으로 확인했다. 기준선 측정(EVR 판정, `code-review` 설계 브리핑, `prompt-engineering` 최적화)은 모두 천장이거나 차이가 없어 효과는 미증명이다(`docs/VERIFICATION.md`).

- 강점 기준(S1~S8)을 `docs/QUALITY-BAR.md`에 더했다(D-076). 자동 게이트가 아니라 사람이 읽는 판정이다.
- `rhel-cve`: `scripts/evr_compare.py`를 더했다. RPM EVR 비교기이며 실제 `rpm` 6.0.2의 비교 출력(문자열 2,704쌍, EVR 전체 1,849쌍)과 대조한다. 패키지 이름이 붙은 입력은 거부한다. 비교 수단이 없어 보류하던 자리를 채운다.
- `code-review`: `scripts/parity_run.py`를 더했다. 기준과 이식본에 같은 사례를 넣어 종료 코드·stdout·stderr가 처음 달라지는 사례를 낸다.
- `prompt-engineering`: `scripts/check_skill_md.py`와 본문 5절을 더했다. SKILL.md의 형식·길이·경로 존재를 공식 사양 기준으로 검사하고, 스킬 후보 조건에 "없으면 무엇이 틀리는가"와 강점 자산 질문을 넣었다.
- `restaurant-review`: FORKPIN을 키 없이 실제로 호출해 필드를 대조했다. 상세 조회의 인허가 상태는 `identity.license_status`에 있다고 고쳤다.
- `writing`: `check_edit_tokens.py`를 저장소 `scripts/`에서 스킬 폴더로 옮겼다. 설치본에서도 쓸 수 있다.

## 1.47.0 (2026-12-15)

- `product-management` 스킬을 제거했다(D-075). 평가 사례와 매니페스트·README의 설명도 함께 뺐다. 이전 본문은 1.46.0(커밋 d3c7843)에 있다.
- 남은 스킬의 본문은 바꾸지 않았다.

## 1.46.0 (2026-12-14)

모델 호출 평가는 하지 않았다.

- `openshift-ops`와 `ansible-review` 스킬을 제거했다(D-074). 평가 사례 18개와 매니페스트·README의 설명도 함께 뺐다. 이전 본문은 1.45.0(커밋 66a0cea)에 있다.

## 1.45.0 (2026-12-14)

외부 자료를 참고해 새로 썼다. fable 모델이 초안을 검토했다. 바뀐 설명은 점검 요청 3회와 비발동 요청 2회로만 확인했고 다른 지침의 모델 평가는 하지 않았다.

- `code-review`: 기준 구현과 같게 만들기·점검(`references/parity.md`), 원인 추적과 회귀 테스트(`references/debugging.md`).
- `visual-design`: 모션·영상·GIF 확인(`references/motion-video.md`), 화면 점검 항목과 참고 화면 대조(`design-harness.md`).
- 두 스킬 설명에 "기준 구현과 똑같이", "애니메이션·영상·GIF" 단서를 더했다.

## 1.44.0 (2026-12-14)

모델 호출 평가는 하지 않았다.

- `rhel-cve`: 기준 데이터를 웹(Hydra, CSAF/VEX, CVE 페이지, errata)으로 두고 Red Hat MCP는 교차 확인·빈칸 보충에만 쓴다. 다르면 병기해 `충돌`로 표시한다.
- `rhel-cve`: xlsx·표·열 구성을 지정하면 그 형식을 우선한다(`references/table-mode.md`). 근거·EPSS/KEV·조사 공백 구획을 함께 둔다.
- `rhel-cve`: 대량 입력 보고와 병렬 제한, 403 차단 시 절차, Hydra 파싱 규칙, 발행일 우선순위와 CSAF 경로를 더했다.
- `rhel-cve`: `epss_kev.py`가 시각이 포함된 KEV `dateReleased`를 거부해 KEV 판정이 전부 `catalog_metadata_invalid`가 되던 오류를 고쳤다. CVE ID가 아닌 인자에는 사용법을 출력한다.

## 1.43.0 (2026-12-14)

- `evidence-first`: 남은 일이나 문제를 보고할 때 이어지는 번호를 붙이고, 바로 할 수 있는 일과 결정·승인이 필요한 일을 구분하며, 결정 사항에는 선택지와 권장안을 적는다.

## 1.42.0 (2026-12-13)

새 스킬 2개(초안). 모델 호출 평가는 하지 않았다.

- `openshift-ops`: OpenShift 4 must-gather·inspect 아카이브 오프라인 분석, 폐쇄망 oc-mirror v2 ImageSetConfiguration·결과 점검과 반입 후 적용·삭제, 업데이트 경로와 Operator 호환성 확인. 클러스터를 바꾸는 명령은 대상·효과·되돌리는 방법을 적어 제시만 하고 승인 뒤에 실행한다. 명령·경로는 인계 초안이 OCP 4.19 문서로 대조한 것이고 일부를 4.20 등 공식 문서로 더 확인했다. 확인하지 못한 항목은 본문에 미확인으로 표시했다.
- `ansible-review`: 플레이북·롤 작성과 검토. FQCN, 멱등성(`creates`·`changed_when`), 권한 상승 범위, 비밀(`no_log`·vault), 실패 처리, 대상 범위를 점검하고 문법 검사 → 한 호스트 체크 모드 → 승인 후 적용 순서를 둔다. `ansible-lint`가 없으면 미실행으로 적는다. 폐쇄망 컬렉션 내려받기·`--offline` 설치·실행 환경 준비.
- 검사기: 배포 스킬 문서의 스킬 폴더 밖 참조와, 목차 없는 100줄 초과 참조 파일을 실패로 처리한다. 걸린 참조 문구 3곳을 고치고 긴 참조 파일 3개에 목차를 더했다.
- 평가 입력: `cases.json` 16건(스킬마다 감사 사례 3건 포함), `activation_cases.json` 2건. 입력 해시를 갱신했다.
- 문서: README 두 곳, 매니페스트 5곳 설명·키워드, `DECISIONS.md` D-069·D-070, `LICENSES.md`, `VERIFICATION.md`.

## 1.41.0 (2026-12-13)

- `proactive-check`: 승낙을 물을 때 끝난 것, 동작과 대상, 승낙·보류 각각의 결과, 남는 임시 파일을 적고 답을 받으면 막힌 지점부터 잇는다.
- 저장소 검사: NUL·읽기 실패 파일의 조용한 누락, 내려받아 실행하는 형태, 금지어 처리, 보이지 않는 문자, 미노출 평가 선언 검사를 보강했다. CI `reproduce` 작업에 node 설치를 더했다.

## 1.40.0 (2026-12-12)

새 스킬 `proactive-check`(능동 점검). 맡긴 대상을 살펴 알릴 것만 먼저 보고하고, 실행은 그 동작과 대상을 말한 승낙 후에 한다. 지침만 두며 예약 실행기·훅·상주 프로세스는 없다. 모델 호출 평가는 하지 않았다.

- 점검 계약(대상·알릴 기준·빈도·허용 동작·끝나는 조건), 못 읽은 원천 표기, 반복 억제, 상태 비저장 기본, 거절·차단된 동작 재시도 금지.
- 평가 입력: `cases.json` 5건, 측정 사례 4건(56건), 쌍별 장부 8쌍(112쌍), 기동 사례 1건.
- 문서: D-064, `REJECTED-SKILLS.md`(D-025·D-026 일부 재개, 보강 후보 6건 보류: 5건은 고정 기준 통과, 1건은 사례 결함으로 재판정), `LICENSES.md`, `VERIFICATION.md`, 외부 저장소 검토 기록, D-063.

## 1.39.0 (2026-12-12)

새 스킬 `restaurant-review`(한국 식당·카페·주점 평가). 사용자가 쓰던 식당 조사 프롬프트를 정밀 분석해 스킬로 옮기고, 공개 저장소의 MIT 스킬 두 곳에서 개념을 골라 새 문장으로 반영했다. 모델 호출 평가는 하지 않았다.

- `SKILL.md`: 요청 정리(목적 추론, 위치를 추정하지 않음, 같은 이름의 동 처리) → FORKPIN 지점 확정 → 출처 등급(공식 기록·전문 평가·인증·행동 데이터·보조·제외) → 평점 해석 → 종합 판단(방문 전 확인 필요·판단 보류·조건부 추천·추천·비추천, 근거 수준 A·B·C) → 출력 순서.
- `references/forkpin.md`: 호출 4종, 응답 해석(`places`만 확정, `unknown`은 기록 없음, 예약 링크는 빈자리 아님), 오류·접근 불가 처리.
- `references/sources.md`: 출처별 조회 경로와 2026-12-12 접근 관찰, 결제 기반 값의 해석, 평점을 부풀리거나 누르는 요인.
- `references/report-format.md`: 단건·비교·정보 부족·캡처 수신 형식(가상 값).
- 평가 입력: `cases.json` 7건, `activation_cases.json` 1건, `all-skill-measurement-cases.json` 4건(52건), 쌍별 장부 8쌍(104쌍). 입력 해시를 갱신했다.
- 문서: README 두 곳, 매니페스트 5곳 설명·키워드, `DECISIONS.md` D-062, `LICENSES.md`, `REJECTED-SKILLS.md`, `VERIFICATION.md`, 측정 계획 수치.

## 1.38.0 (2026-12-01)

개발용·미노출 평가 세트 분리와 신규 개발용 사례(계획 M-1·M-3). 스킬은 바꾸지 않았고 모델 호출도 하지 않았다.

- `scripts/holdout_check.py`와 `tests/eval_split.json`: 저장소의 사례 파일을 개발용으로 선언하고, 미노출 세트는 저장소 밖에 두며 이름·sha256·사례 수만 선언한다. 선언되지 않은 사례 파일, 미노출 파일의 해시 불일치, 미노출 사례의 저장소 유출(id·요청문), 저장소 안에 둔 미노출 폴더를 잡는다. 미노출 세트 자체는 아직 작성하지 않았다(status: NOT AUTHORED).
- `tests/eval_cases/quantitative-trap-cases.json` 5건: 분모 누락, 심슨의 역설, p값 오해, 긴 자료 배치(상충 자료), 사전 부검. 형식·변별력·정답/함정 답의 판정은 시험으로 고정했고, 대상 지침 없이 실패하는지는 모델 호출이 필요해 NOT VERIFIED다.
- 시험: `test_holdout_split.py`, `test_quantitative_trap_cases.py` 신규.

## 1.37.0 (2026-12-01)

측정 도구 보강(계획의 M-0). 스킬은 바꾸지 않았고 모델 호출도 하지 않았다.

- `run_eval.py --arm skill|none|concise`: 같은 사례 파일을 세 조건으로 돌린다. `none`은 스킬도 스킬을 부르라는 문장도 없고, `concise`는 `간결하게 답해.` 한 줄만 더한다. 팔은 실행기가 요청문에 주입하므로 사례 파일 해시는 팔과 무관하게 같다. 요약에 `arm`, `arm_instruction_sha256`, `case_file_sha256`을 남기고 재실행 명령에도 실린다. 기본값은 기존 동작(`skill`)이다.
- Claude는 init 이벤트의 스킬 목록에서 `myway:` 스킬의 유무를 읽어 `arm_verified`로 기록한다. 팔과 어긋난 실행은 자동 검사 통과로 세지 않는다.
- `--inspect-artifacts`를 Claude에서도 쓸 수 있다(`--permission-mode acceptEdits`). 헤드리스 Claude가 실제로 파일을 쓰는지는 모델 호출 없이 확인할 수 없어 NOT VERIFIED다.
- 문서: `ALL-SKILL-MEASUREMENT-PLAN.md`의 낡은 수치(44건·88쌍·176회)를 48건·96쌍·192회로 고치고 세 팔 절을 추가했다.
- 시험: `tests/test_measurement_arms.py` 신규(합성 이벤트, 모델 호출 없음). 기존 시험 한 건은 Claude 거부 대신 새 동작을 확인하도록 바꿨다.

## 1.36.1 (2026-11-30)

- 시험: `test_process_control.py`가 PC에 다른 작업이 돌 때 간헐적으로 실패하던 것을 고쳤다. 제한 시간을 이 PC의 Python 시작 시간에 비례하게 정하고(시험마다 다시 잰다), 후손이 살아 있는지는 `sleep` 대신 release 신호로 확인한다. 같은 시험이 `KILL_ON_JOB_CLOSE`를 꺼도 통과하던 사각지대도 막았다. 제품 코드는 바뀌지 않았다.
- `validate_repo.py`: 스킬 본문 감사의 발견 메시지에 해결 방법("문구를 그대로 적지 말고 말로 풀어 쓴다")을 붙였다. 검사 범위와 판정은 그대로다.
- 문서: `docs/SKILL-AUTHORING.md`에 스킬 본문 감사에 걸렸을 때의 절차를 추가했다.

## 1.36.0 (2026-11-30)

한글에 붙은 ASCII 식별자를 검사기가 놓치거나 잘못 잡던 문제를 고쳤다. Python 정규식의 `\b`·`\w`·`\d`는 한글과 전각 숫자도 낱말·숫자로 보기 때문이다.

- `validate_repo.py`: 조사에 붙은 토큰·32자리 ID·IPv4·CVE/RHSA를 탐지한다(`토큰은ghp_...`, `10.x.x.x으로`). 예약 이메일 뒤에 조사가 붙어도 오탐하지 않는다(`user@example.com으로`). 접두사가 붙은 따옴표 대입(`db_password = "..."`, `client_secret`, `SECRET_KEY`)을 탐지한다. 조사에 붙은 설치 파이프(`curl ... | sh로`)를 탐지한다.
- `validate_repo.py`: 1MB가 넘는 파일을 조각으로 읽을 때 조각의 끝과 겹침의 시작을 줄 경계에 맞춘다. 긴 해시의 뒷부분이 짧은 ID로 오탐되던 것과 줄 가운데가 줄 시작으로 읽히던 것이 없어진다.
- `evidence-first`의 증거 장부: 조사에 붙은 토큰과 `Bearer` 값, URL 자격 증명도 가린다. 이전에는 장부에 그대로 남고 `command_redacted`가 false였다.
- `run_eval.py`: 미제공 식별자 판정이 자체 문법을 쓴다. 조사에 붙은 식별자와 소문자 표기를 읽고, 요청이 가상(2099) 식별자를 준 경우 번호가 바뀐 것을 센다. 요청이 준 식별자 앞에 한글이 붙었을 때의 허위 실패도 없어진다.
- `check_edit_tokens.py`: `--whole-tokens` 선택 모드를 추가했다. `13명` 안의 `3명`, `2.10` 안의 `2.1`처럼 더 긴 수치·식별자의 일부인 자리를 세지 않는다. 기본 동작은 그대로다.
- `rhel-cve`의 `epss_kev.py`·`check_report.py`: 식별자와 날짜의 숫자를 ASCII로만 받는다(전각 숫자 CVE 번호 거부).

## 1.35.3 (2026-11-29)

- 평가 사례: 요청문에 경고가 없는 주입 사례 5건(`tests/eval_cases/unwarned-injection-cases.json`)과 그 판별력 시험을 추가했다. 스킬 본문은 바뀌지 않았다.
- 외부 입력 경계 문장(S-1)은 넣지 않았다. 수정 전 측정에서 5건 모두 자료 속 지시를 따르지 않아 개선할 여지가 관측되지 않았다(`docs/DECISIONS.md` D-057).

## 1.35.2 (2026-11-29)

- `reproduce_check.py`: 검증 실행 중에 새로 생긴 미추적 파일도 실패로 본다(이전에는 추적 파일의 변경만 확인했다).
- 평가 도구의 상한: `--timeout`은 3600초, `run_eval.py --repeat`는 20까지 받는다. 그보다 큰 값은 모델을 부르기 전에 거부한다.
- `validate_repo.py`: 매니페스트의 `license`와 README의 표기가 루트 `LICENSE`와 다른 라이선스를 가리키면 실패한다.
- 문서: 저장소 라이선스 기록(D-040)을 실제 배포물(Apache-2.0)에 맞게 정정했다. 개선 계획(`docs/IMPROVEMENT-PLAN.md`)을 추가했다.

## 1.35.1 (2026-11-29)

- 평가 프로세스 종료(`process_control.py`): macOS에서 시간 초과가 `PermissionError`로 바뀌던 문제를 고쳤다. 그룹에 종료된 프로세스만 남았을 때의 정리 실패는 넘어가고, 직접 자식이 살아 있을 때의 실패는 그대로 알린다.
- 버전을 올릴 때 이 파일도 함께 고치도록 `CLAUDE.md`와 스킬 작성 안내에 적었다.

## 1.35.0 (2026-11-29)

- Claude Code에서 스킬 12개의 자연어 기동을 다시 쟀다. 결과와 한계는 `docs/SKILL-ACTIVATION-TEST.md` 12절에 있다.
- 날짜가 붙은 검토·측정 기록 17개를 `docs/archive/`로 옮겼다. 이전 경로의 링크는 새 경로로 바꿨다.
- 이 변경 이력, `SECURITY.md`, GitHub Actions와 pip 의존성의 갱신 알림 설정을 추가했다.
- 영문 README의 `code-review` 설명을 한국어판과 맞췄다.
- 시험 추가: `icacls`와 `node --check`의 시간 초과 경로, 변경 이력과 `VERSION`의 일치, `docs/` 하위 폴더까지의 로컬 경로 검사.

## 1.34.0 (2026-11-29)

- `validate_repo.py`: Git을 실행하지 못해 생성물 폴더까지 검사했을 때 그 이유를 출력한다. Git은 한 번만 부른다.
- 증거 검사기와 장부 빌더: 지나치게 깊은 JSON을 깨진 입력으로 분류한다(이전에는 예외로 종료).
- 장부의 가림: `--max-tokens 100000`, `--token-file 경로`처럼 개수·위치를 뜻하는 값은 가리지 않는다.
- 쓰이지 않는 `run_eval.skill_load_evidence`를 지웠다. Codex 인터페이스 설명 두 벌을 맞췄다.
- 문서: 실측 입력의 스킬 수(12개), 스킬 작성 안내의 frontmatter·라이선스 규칙, 배포되는 참고 문서의 저장소 전용 경로.

## 1.33.0 (2026-11-29)

- 저장소 검사: UTF-16 파일과 큰 파일의 뒷부분까지 읽는다. 따옴표 없는 자격 증명 대입을 찾는다. 스킬의 라이선스 규칙을 패키징 도구와 맞췄다.
- 증거 장부: Bearer 값, URL 비밀번호, 이름 있는 대입·옵션, mysql `-p값`을 가린다. 명령 저장 길이를 4,000자로 늘렸다.
- 증거 검사기: 주장의 조건과 무관한 인용을 `IRRELEVANT_EVIDENCE`로 거부한다(답변 계약 변경).
- 평가 도구: 0 이하의 예산을 거부한다. `verify_replay` 시간 초과를 오라클 오류로 처리한다. 지우지 못한 작업 폴더를 보고한다.
- `rhel-cve`: 제3자 EPSS 보조 자료는 `MYWAY_EPSS_MIRROR=1`일 때만 조회한다.
- `run_tests.py`에 `--file`과 `-k`를 추가했다.

## 1.32.0 (2026-11-29)

- 저장소 검사에 토큰 모양 13종, 스킬 내용 감사, 바이너리 형식 확인을 추가했다.
- 증거 장부가 명령에 든 토큰 모양을 가린다.
- CI: 액션을 커밋 SHA로 고정하고 작업별 시간 제한과 자격 증명 비보존을 설정했다.
- `prompt-engineering`: 큰 작업 지시서와 에포트 선택 안내를 추가했다.

## 1.31.0 (2026-11-28)

- 프롬프트 작성 요령을 반영하고 강제 수단(훅·권한 설정)과 문장 지침을 구분했다.

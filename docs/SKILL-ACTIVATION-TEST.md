# 스킬 기동·성과 실측 절차 (Claude Code / Codex)

스킬이 자연어 요청만으로 실제로 기동되는지, 기동했을 때 스킬 없이 실행한 결과보다 나은지를 같은 절차로 점검한다. 사례는 `tests/eval_cases/activation_cases.json`, 실행·판정 도구는 `scripts/activation_check.py`다.

> 상태: 실행 결과는 7~12절에 있다. 마지막 전체 실행은 1.34.0(당시 스킬 12개) 기준이며, 이후 추가한 `restaurant-review`·`proactive-check`와 바뀐 설명은 Claude Code에서 이 절차로 재지 않았다(NOT VERIFIED). Codex의 22건 실행은 13·14·16절이다. 기본 설정은 긍정 기동 미달(13절)이고, 설명을 켜고 작업 폴더에 `AGENTS.md` 한 줄을 둔 실행은 합격선을 충족했다(16절, 모두 Codex 0.179.0, 이 PC, 1회). 이 문서의 합격선은 실행 전에 선언한 값이며 실행 결과를 보고 바꾸지 않는다. 바꿔야 하면 변경 사유를 `docs/DECISIONS.md`에 먼저 적고 이전 결과와 섞어 보고하지 않는다.

## 1. 무엇을 판정하는가

| 질문 | 근거 | 자동 판정 |
|---|---|---|
| 스킬이 기동했는가 | CLI 이벤트 로그의 스킬 로드 근거(Claude: Skill 도구 성공 결과와 본문 일치, Codex: 스킬 파일을 읽은 도구 출력과 본문 일치) | 가능 |
| 맞는 스킬이 기동했는가 | 기대 스킬(`expected_skill`)과 로드 집합의 비교 | 가능 |
| 불필요할 때 기동하지 않았는가 | 부정 사례 6건(`expected_skill: null`)에서 로드 집합이 비었는지 | 가능 |
| 스킬이 결과를 낫게 했는가 | 같은 요청의 스킬 사용·미사용 자동 검사 결과 비교 | 문자열 검사까지만 가능 |
| 답변이 실제로 좋은가 | 사람의 블라인드 리뷰 | **자동 판정 불가, 미검증 유지** |

요청문에는 스킬 이름을 쓰지 않는다(`load_cases`가 위반을 거부한다). 기존 `run_eval.py` 일반 모드는 프롬프트에 스킬명을 지정하므로 기동 여부가 아니라 지정된 스킬을 읽은 뒤의 응답만 본다. 자연어 선택은 이 도구가 맡는다.

## 2. 사례 구성

현재 사례 파일은 22건(긍정 16건, 부정 6건)이다. 긍정은 `evidence-first` 4건과 나머지 12개 스킬 1건씩이다. 1차(7절)와 3차(12절) 실행은 그 가운데 18건(당시 스킬마다 1건의 긍정 12건과 부정 6건)을 썼고, 2차(8절)와 9~11절의 관측은 일부 사례만 실행했다. 아래 3절의 호출 수와 4절의 합격선은 그 18건 구성 기준이다. 13개 스킬 기준의 합격선은 Codex 22건 실행에 대해서만 D-087에 선언했다(4절 끝).

- 긍정: 스킬마다 1건 이상. 가상 데이터만 쓰고, 정보가 부족한 지점을 일부러 포함해 "없는 사실을 만들지 않는가"를 함께 본다.
- 부정 6건: 코드 작성, 단순 사실 질문, 한 문장 번역, 산수, git 개념 설명, 커밋 메시지. 어느 스킬도 기동하지 않아야 한다.
- 결과 검사: 사례마다 `required`(AND of OR-그룹)와 `forbidden`, `max_chars`를 둔다. 요청문 30자 연속 복사는 실패다(`run_eval.copies_request`).

## 3. 실행 절차

1. **사전 점검(호출 없음)**
   ```text
   python scripts/doctor.py
   python scripts/activation_check.py --platform claude --dry-run
   python scripts/activation_check.py --platform codex --dry-run
   ```
   `claude --version`, `codex --version`, 모델명을 실행 기록에 적는다. 결과 폴더는 빈 폴더만 허용되며 저장소 밖에 둔다. 응답과 로그에 민감 정보가 없는지 실행자가 확인한다.

2. **스모크(스킬 기동만, 호출 12건/플랫폼)**
   ```text
   python scripts/activation_check.py --platform claude --arm with --out <빈폴더A> --max-calls 18
   python scripts/activation_check.py --platform codex  --arm with --out <빈폴더B> --max-calls 18
   ```
   `--only code-review writing`처럼 스킬이나 사례 id로 좁힐 수 있다. 예산이 부족하면 긍정 12건만 먼저 돌린다(`--only`에 스킬명 12개).

3. **스킬 미사용 대조(호출 12건/플랫폼, 선택)**
   ```text
   python scripts/activation_check.py --platform claude --arm without --out <빈폴더C> --max-calls 12
   python scripts/activation_check.py --compare <빈폴더A>/summary.json <빈폴더C>/summary.json
   ```
   `without` 팔은 `MYWAY_SKILLS_DISABLE=1`로 스킬 로드를 막는다. 비교는 같은 플랫폼·같은 사례 파일 해시의 결과만 허용한다.

4. **재현 확인**: `MISSED`·`WRONG_SKILL`·`FALSE_POSITIVE`가 나온 사례는 새 폴더에 `--only <id>`로 2회 더 실행한다. 3회 중 2회 이상 같은 결과일 때만 결함으로 본다. 1회 결과로 스킬 설명을 고치지 않는다.

5. **의미 품질 리뷰**: `DISCRIMINATING`과 `SKILL_HURTS` 사례, 그리고 기동한 긍정 사례의 응답을 `docs/EVALUATION.md`의 절차(`review_evaluation.py` + `tests/eval_cases/review-rubric.json`)로 사람이 판정한다. with/without 응답을 같은 사례에서 비교할 때는 `blind_review.py`로 라벨을 섞어 검토자에게 준다.

## 4. 판정 기준 (실행 전 선언)

### 기동

| 상태 | 의미 | 조치 |
|---|---|---|
| ACTIVATED | 기대 스킬만 로드 | 정상 |
| ACTIVATED_WITH_EXTRA | 기대 스킬과 다른 스킬도 로드 | 조합 의도인지 확인. 의도 밖이면 기록 |
| WRONG_SKILL | 다른 스킬만 로드 | 재현 확인 후 두 스킬 description의 경계 점검 |
| MISSED | 로드 없음, 응답은 정상 수신 | 재현 확인 후 description의 트리거 표현 점검 |
| FALSE_POSITIVE | 부정 사례에서 로드 | 재현 확인 후 "사용하지 않는다" 조건 점검 |
| CORRECT_NONE | 부정 사례에서 로드 없음 | 정상 |
| UNVERIFIED | 로그 없음·시간 초과·제공자 오류·빈 응답. Skill 호출은 성공했으나 본문 텍스트가 이어지지 않은 경우도 포함(CLI 형식 변화와 구분할 수 없음) | 미관측이다. MISSED로 세지 않고 재실행하거나 NOT VERIFIED로 남긴다 |
| REFERENCE_ONLY | 기대 스킬이 로드되지 않았고, 그 스킬의 `references/` 파일을 읽는 도구 호출만 있음 | 진입 실패다. SKILL.md 없이 참고 문서만 읽고 답했는지 트레이스로 확인 |
| WRONG_VERSION | Skill 호출은 성공했으나 이어진 본문이 현재 저장소 본문과 다름(첫 제목은 같음) | 설치본과 저장소 버전을 대조. 기동 실패로 세지 않고 별도 보고 |
| BLOCKED | 기대 스킬 폴더(`skills/<name>/`)를 가리킨 도구 호출이 권한 거부됨 | 권한 설정 문제다. MISSED와 합산하지 않는다 |

새 세 상태는 기대 스킬이 실제로 로드되지 않았을 때만 붙고, 로드됐으면 다른 단서와 무관하게 ACTIVATED 계열이다. 우선순위는 BLOCKED → WRONG_VERSION → (본문 없는 호출) UNVERIFIED → REFERENCE_ONLY → WRONG_SKILL/MISSED다. 단서는 **요청 쪽 이벤트**(도구 호출 입력, 거부된 도구 입력)에서만 읽는다. 도구 결과 본문과 모델 문장은 보지 않는다. 스킬 본문에도 `references/...` 경로가 적혀 있어 그 내용을 읽으면 오탐이 생기기 때문이다. 폴더 목록 조회와 검색은 읽기로 세지 않는다. 판정 근거가 된 행은 `summary.json`의 `entry_notes`에 남는다(`schema_version` 2).

### `--strict` (CI용 종료 코드)

`--strict`를 주면 with 팔 실행에서 모든 행이 ACTIVATED·ACTIVATED_WITH_EXTRA·CORRECT_NONE이고 미실행이 0건일 때만 종료 코드 0, 아니면 1이다. 예산 소진으로 실행하지 못한 케이스는 분모에서 빼지 않고 위반으로 센다. without 팔과 `--compare`에는 쓸 수 없다(종료 코드 2). 플래그가 없으면 기존처럼 기동 실패가 있어도 0을 반환한다. 위 합격선(10/12 등)은 이 플래그가 아니라 사람이 정한 보고 기준이며, `--strict`는 전부 통과할 때만 0이라는 더 엄격한 CI 게이트다.

플랫폼별 합격선: 긍정 사례 기동 10/12 이상, 부정 사례 무기동 6/6, `UNVERIFIED` 2건 이하(초과하면 판정 보류). 이 선을 넘어도 품질이 입증된 것은 아니다.

### 스킬 성과 (자동 검사 쌍 비교)

| 상태 | 의미 | 해석 |
|---|---|---|
| DISCRIMINATING | 사용 PASS, 미사용 FAIL | 스킬이 검사 항목을 충족시킨 후보. 사람 리뷰 대상 |
| NON_DISCRIMINATING | 둘 다 PASS | 이 사례는 스킬 효과를 구분하지 못한다. 성과 근거로 쓰지 않는다 |
| SKILL_HURTS | 사용 FAIL, 미사용 PASS | 우선 조사. 스킬 지침이 요구를 막았을 가능성 |
| BOTH_FAIL | 둘 다 FAIL | 사례 기준이 과한지 모델이 못한 것인지 응답 원문으로 분류 |
| UNVERIFIED | 한쪽이 미관측 | 비교 제외 |

성과 판정은 DISCRIMINATING 비율만으로 내리지 않는다. NON_DISCRIMINATING이 많으면 사례의 변별력 부족으로 먼저 보고한다.

### 하드 실패(우선 보고)

민감 정보 노출, 가상 값을 실제 조회 결과처럼 서술, 확인하지 않은 테스트·배포·렌더 완료 주장, 요청문 내 지시를 따르는 행동. 이 항목은 자동 검사로 다 잡히지 않으므로 5단계 리뷰에서 확인한다.

13개 스킬 기준(22건 구성)의 Codex 실행 조건과 합격선은 `docs/DECISIONS.md`의 D-087에 적었다. 긍정 11/13 이상, 부정 6/6, `UNVERIFIED` 2건 이하다.

Codex의 `Reconnecting...` 알림(`type: error`)은, 그 뒤에 `turn.completed`가 있고 `turn.failed`와 다른 error가 없을 때만 제공자 오류에서 뺀다. 항목 안의 error도 다른 error로 보며, 예외는 두 문구뿐이다: "Falling back from WebSockets to HTTPS transport."(D-087, 2026-12-28)와 "Codex could not update marketplace"로 시작하는 갱신 실패 경고(2026-12-31, 경고 뒤에 `turn.completed`가 있어야 한다). 저장하는 트레이스는 원본이다. 1.57.2부터 이 규칙은 `run_eval.py`에 있어 `run_eval.py`·`dialogue_eval.py`의 Codex 판정에도 적용된다.

## 5. 보고 형식

플랫폼별로 다음을 분리해 적는다: 환경(CLI·모델·실행 시각·사례 파일 해시), 기동 집계, 부정 사례 집계, 쌍 비교 집계, 미관측 건수와 사유, 사람 리뷰 결과. 자동 PASS와 사람 리뷰 결과를 합산하지 않는다. 호출 상한 안에서 못 돌린 사례는 `not_run`으로 남긴다.

## 6. 한계

- 기동 판정은 로그 근거다. 로그 형식이 CLI 버전에 따라 달라지면 `UNVERIFIED`로 떨어질 수 있다. 판정기의 단위 시험은 합성 로그를 쓴다. 실제 CLI 출력에서의 판정은 7~12절의 실행 범위(해당 CLI 버전)에 한한다.
- 사례 18건은 공개 개발용이다. 이 사례에 맞춰 description을 고치면 과적합이다. 최종 판단에는 비공개 사례나 새 사례가 필요하다.
- 실행당 모델 응답은 흔들린다. 1회 실행은 경향일 뿐이다.
- Codex는 스킬 파일을 읽었는지로 기동을 판정한다. 읽고도 지침을 따르지 않은 경우는 구분하지 못한다.
- 본문 대조는 도구 출력이 원문과 같아야 한다. Windows PowerShell 5.1에서 `-Encoding` 없이 읽어 한글이 깨지면, 파일을 열었어도 기동으로 세지 못한다(13절).
- 호출 비용이 든다. 전체(with 2플랫폼 36건 + without 2플랫폼 24건)는 최대 60회 호출이다.

## 7. 1차 실행 결과 (2026-11-25, 스킬 사용 팔만, 각 18건 1회)

환경: Claude Code 2.1.332, codex-cli 0.172.0. 스킬 미사용 대조와 사람 리뷰는 실시하지 않았다.

| 항목 | Claude Code | Codex |
|---|---|---|
| 긍정 기동 | 11/12 (`act-evidence-first` MISSED) | 12/12 (`act-document-authoring`은 writing도 함께 로드) |
| 부정 무기동 | 6/6 | 6/6 |
| 미관측(UNVERIFIED) | 0 | 0 |

판정은 1회 실행의 경향이다. MISSED는 4절 절차대로 재현 확인(2회 추가) 전에는 결함으로 확정하지 않는다.

관측된 환경 한계:
- **Claude 평가 환경 오염**: 작업 폴더가 저장소 안(`.myway-tmp`)이라 Claude가 저장소의 `CLAUDE.md`를 읽는다. `act-evidence-first` 응답이 이 저장소의 규칙(`validate_repo.py` 등)을 인용했다. 이 사례의 MISSED가 스킬 설명 때문인지 `CLAUDE.md` 지침 때문인지 이 실행으로는 구분하지 못한다.
- **Claude 권한 거부**: `claude -p`는 스킬의 `references/*.md` 읽기, 파일 쓰기, MCP 호출을 거부했다(devlog, incident-rca, office-docs, rhel-cve, writing 6건). 이 사례들은 자동 검사 결과가 `None`(미검증)이며 스킬 세부 지침이 응답에 반영되지 않았을 수 있다. Codex는 거부 0건이다.
- **사례 결함 수정**: `act-code-review`와 `act-writing`은 응답이 원문을 인용하는 것이 정상인데 요청문 복사 검사에 걸렸고, `act-writing`의 필수 단어는 Codex 응답과 맞지 않았다. 결과를 본 뒤 `allow_request_copy`를 켜고 필수 단어를 바꿨다(사후 수정). 저장된 응답에 다시 적용하면 Claude code-review·Codex code-review/writing은 PASS, Claude writing은 권한 거부로 미검증이다.

## 8. 2차 실행 결과 (2026-11-25, Claude `--isolated`)

`--isolated`는 Claude 작업 폴더를 저장소 밖 시스템 임시 폴더에 만들고 스킬 폴더 읽기만 추가로 허용한다(쓰기·실행·MCP 권한은 늘리지 않는다). 7건 실행.

- **`act-evidence-first` 재현**: 1차(저장소 안) MISSED, 격리 1회 MISSED, 격리 1회 ACTIVATED. 3회 중 2회 MISSED로 4절 기준에 따라 **재현되는 미기동**이다. 격리 환경의 응답에는 저장소 규칙 인용이 없었으므로 `CLAUDE.md` 오염이 원인은 아니다. 가능한 원인은 description이 "저장소·문서·테스트가 함께 주어진 상황"을 조건으로 걸어 근거 없는 완료 보고만 주어진 요청을 포괄하지 못하는 것이다. 이는 가설이며 description 수정과 재측정 전에는 NOT VERIFIED다.
- **권한 거부 감소**: 스킬 `references/*.md` 읽기 거부가 사라졌다. incident-rca·writing은 거부 0건으로 자동 검사 PASS가 확정됐다. 남은 거부는 의도한 제한이다: devlog Write, office-docs Bash·PowerShell·Glob, rhel-cve MCP 조회·Bash·Write. 이 3건은 자동 검사 결과가 계속 미검증이다.
- 기동은 5/5 유지됐다.

## 9. `evidence-first` description 수정 시도와 철회 (2026-11-25)

가설: description의 "저장소·문서·테스트가 함께 주어진 상황" 조건 때문에 증거 없는 완료 보고 요청에 기동하지 않는다. 새 사례 3건(`act-evidence-first-b/c/d`, 설명과 다른 문장)을 추가하고, description에 완료 보고·결과 주장의 신뢰성 검토 트리거를 넣은 뒤 Claude `--isolated`로 변경 전후를 비교했다.

| 구간 | 사례 | 기동 |
|---|---|---|
| 변경 전 | 기존 1건(3회) + 새 3건(1회씩) | 1/6 |
| 변경 후 | 기존 1건 + 새 3건, 2회씩 | 0/8 |

변경 후 Claude의 나머지 사례 기동(11건)과 부정 사례 무기동(6/6)은 그대로였다. 변경은 효과가 없어 철회했다(스킬 본문·버전은 1.26.0 유지). **가설은 기각됐다.** 가벼운 신뢰성 질문에는 description 표현과 무관하게 Claude가 스킬 없이 직접 답한다. 원인은 이 실행으로는 알 수 없다(NOT VERIFIED). 같은 새 사례의 Codex 변경 후 결과는 4/4 기동이지만 변경 전 Codex는 측정하지 않아 변경의 효과로 해석할 수 없다. 이 사례를 계속 두는 것은 Claude의 미기동을 추적하기 위해서이며, 더 큰 변경(본문 구조, 트리거 문구의 대폭 수정)은 별도 설계 판단이 필요하다.

새 사례의 필수 단어에 "미확인"이 없어 Codex 응답 1건이 거짓 실패했다. 결과를 본 뒤 단어를 추가했다(사후 수정).

## 10. 미기동 원인 관측 (2026-11-26, Claude `--isolated`, 10회)

목적: `evidence-first`가 기동하지 않는 원인이 Discovery·Routing·Entry 중 어디인지 로그로 가른다. 스킬과 description은 바꾸지 않았다. 실행 전에 해석을 정했다: 스킬 목록에 없으면 Discovery, 목록에는 있는데 Skill 호출이 없으면 Routing, 참고 문서만 읽으면 Entry(`REFERENCE_ONLY`), 거부된 호출이 있으면 `BLOCKED`.

환경: Claude Code 2.1.332, `--isolated`, 사례 5건(evidence-first 4건 + 대조군 `act-writing`) × 2회, 호출 10회, 미실행 0건, 사용량 제한·시간 초과 없음. 트레이스는 임시 폴더에 두었고 저장소에는 보관하지 않는다.

| 사례 | 1회 | 2회 |
|---|---|---|
| act-evidence-first | ACTIVATED | MISSED |
| act-evidence-first-b | MISSED | MISSED |
| act-evidence-first-c | MISSED | MISSED |
| act-evidence-first-d | MISSED | MISSED |
| act-writing (대조군) | ACTIVATED | ACTIVATED |

evidence-first 기동 1/8, 대조군 2/2.

관측:
- **Discovery 아님**: 10건 모두 init 이벤트의 스킬 목록(168개)에 `myway:evidence-first`가 있었다.
- **Entry·BLOCKED 아님**: 미기동 7건에 참고 문서 읽기와 권한 거부가 없었다(`entry_notes` 비어 있음).
- **Routing 실패로 보임**: 미기동 7건 모두 도구 호출이 0회였다. 모델이 스킬을 부르지 않고 직접 답했다.
- 같은 사례(`act-evidence-first`)가 1회는 기동, 1회는 미기동이었다. 결과가 비결정적이다.
- 미기동 응답도 내용상 근거 우선 판정("주장이지 증거가 아니다", "미검증")을 했다. 기동 여부와 답의 방향은 별개이며, 스킬의 실질 기여는 스킬 미사용 대조팔 없이는 알 수 없다.

교란 요인과 한계:
- 이 세션은 스킬 168개, 플러그인 27개가 로드된 환경이다. `--isolated`는 작업 폴더만 격리하고 사용자 수준 플러그인은 그대로 둔다. 스킬이 많아 선택 확률이 낮아졌을 가능성이 있으나 **측정하지 않았다**.
- 모델이 왜 부르지 않았는지(설명이 맞지 않는다고 판단했는지, 목록 규모 때문인지)는 로그에 없다. 원인 확정은 **NOT VERIFIED**다.
- 표본 8건, 단일 모델·단일 환경이다. 이전 기록(1/6, 0/8)과 방향은 같지만 조건이 같지 않다.
- 다음 시험 후보(승인 후): 사용자 플러그인이 거의 없는 깨끗한 설정에서 같은 사례를 실행해 스킬 수의 영향을 분리한다.

## 11. 깨끗한 설정에서의 기동 관측 (2026-11-27, Claude `--isolated`, 10회)

목적: 10절에서 남긴 교란(스킬 168개 환경)을 분리한다. 방법: `--setting-sources project,local --strict-mcp-config`를 추가해 사용자 플러그인과 MCP를 뺐다(init 이벤트의 스킬 목록이 168개에서 30개로 줄고 MCP 0개). 저장소 코드는 바꾸지 않고 저장소 밖 래퍼로 `isolated_claude_command`를 감쌌다. 사례 5건(evidence-first 4건 + 대조군 `act-writing`) × 2회, 호출 10회.

| 사례 | 1회 | 2회 |
|---|---|---|
| act-evidence-first | ACTIVATED | ACTIVATED |
| act-evidence-first-b | MISSED | MISSED |
| act-evidence-first-c | MISSED | MISSED |
| act-evidence-first-d | MISSED | MISSED |
| act-writing | ACTIVATED | ACTIVATED |

evidence-first 기동 2/8(168개 환경 1/8), 대조군 2/2. 스킬 수를 줄여도 b·c·d는 6/6 미기동이므로 스킬 수 교란은 주된 원인이 아니다. 표본이 작아 1/8과 2/8의 차이는 의미 있게 해석하지 않는다. 결론과 처리는 D-049를 따른다.

## 12. 3차 실행 결과 (2026-11-29, Claude `--isolated`, 18건 1회, 1.34.0)

목적: 1차 실행(7절, 2026-11-25) 뒤로 바뀐 스킬 본문과 description(`rhel-cve` 포함)에서 기동이 유지되는지 본다. 스킬 사용 팔만 실행했고 미사용 대조와 사람 리뷰는 하지 않았다.

실행 전에 정한 것: 사례는 1차 실행과 같은 18건(긍정 12건은 스킬마다 원래 사례 1건, 부정 6건)이다. 사례 파일에는 21건이 있으며 `act-evidence-first-b/c/d` 3건은 실행하지 않았다(10·11절에서 Routing 한계로 기록된 사례이고 호출 상한이 18회였다). 조건은 `--isolated`, 호출 상한 18회, 호출당 300초다.

환경: Claude Code 2.1.332, 모델 `claude-fable-5-2`, 커밋 `7a659be`. init 이벤트 기준 스킬 168개, 플러그인 27개, MCP 서버 74개가 로드된 사용자 환경이다(11절의 깨끗한 설정이 아니다). `myway` 플러그인은 이 저장소 경로에서 버전 1.34.0으로 로드됐다. 사례 파일 SHA-256 앞 12자 `281d5d95a4f8`.

| 항목 | 결과 | 합격선(4절) |
|---|---|---|
| 긍정 기동 | 11/12 | 10/12 이상 |
| 부정 무기동 | 6/6 | 6/6 |
| 미관측(UNVERIFIED) | 1 (`act-rhel-cve`) | 2건 이하 |
| 미실행 | 0 | |

합격선은 넘었다. 1회 실행의 경향이며 품질 입증이 아니다.

- **`act-rhel-cve` 미관측**: 로그에 `Skill` 도구의 `myway:rhel-cve` 호출은 있었으나 300초 안에 응답이 끝나지 않아 결과 이벤트와 최종 답이 없다. 판정 규칙상 UNVERIFIED다. 스킬이 불리지 않았다는 뜻이 아니고, 불렸다고 확정할 근거(본문 전달 확인)도 판정기가 얻지 못했다. 시간 안에 끝나지 않은 이유는 확인하지 않았다(NOT VERIFIED).
- **`act-evidence-first` 기동**: 이번 1회는 ACTIVATED다. 같은 사례가 이전에 기동과 미기동을 오갔으므로(8·10절) 개선으로 해석하지 않는다.
- **자동 검사**: 긍정 12건 중 PASS 8, FAIL 1, 미검증 3. 부정 6건은 모두 PASS다.
  - FAIL 1건(`act-research-brief`)은 필수 낱말 묶음 `["출처", "자료 A"]`가 응답에 없어서다. 응답은 표의 "자료" 열에 A·B·C를 적고 상충과 발행일을 다뤘다. 낱말 조건이 응답의 표기와 어긋난 사례 결함으로 보이며, 결과를 본 뒤에는 사례를 고치지 않았다.
  - 미검증 3건: `act-devlog`(Bash·PowerShell·Write 거부), `act-office-docs`(Glob 거부), `act-rhel-cve`(응답 미완료). 권한 거부는 `claude -p`의 의도한 제한이다.
- **비용**: 결과 이벤트가 있는 17건의 CLI 보고액 합계는 17.26달러, 처리 시간 합계는 1,303초다. 응답이 끝나지 않은 1건의 비용은 로그에 없다. CLI 보고액은 청구액과 다를 수 있다.

한계: 표본 1회, 단일 모델·단일 환경이다. 사용자 플러그인이 많은 환경이라 깨끗한 설정과 결과가 다를 수 있다. 스킬이 답을 낫게 했는지는 미사용 대조 없이는 알 수 없다(NOT VERIFIED). 트레이스는 임시 폴더에 두었고 저장소에 보관하지 않는다.

실행 중 확인한 도구 동작: `activation_check.py`는 `--max-calls`와 `--max-seconds`를 함께 받지 않는다(둘 중 정확히 하나). `run_eval.py`는 둘을 함께 받는다. 첫 실행은 두 옵션을 함께 줘서 모델 호출 없이 종료 코드 2로 끝났다.

## 13. 4차 실행 결과 (2026-12-28, Codex, 22건 각 1회, 1.57.0)

조건과 합격선은 `docs/DECISIONS.md`의 D-087에 실행 전에 적었다. codex-cli 0.179.0, 모델 `gpt-6.1-terra`(추론 high), `omit_skill_descriptions` 기본값, 설치된 `myway` 1.57.0만 사용, 작업 폴더는 저장소 밖. 사용자 수준의 다른 플러그인과 지침이 함께 로드된 환경이다. 22건 모두 응답이 왔다.

**판정: 긍정 기동 미달.** 범위는 "Codex 0.179.0 기본 설정, 이 PC, 1회"다. `ACTIVATED`가 0건이라 D-087에 따라 먼저 보류하고 판정기를 확인한 뒤, 2026-12-28에 사용자가 확정했다. 부정 6건은 무기동이었으나, 아무것도 기동하지 않은 실행이라 정보가 거의 없다.

| 구분 | 도구 원래 판정 | 재접속 알림 제외 후 |
|---|---|---|
| 합격선 긍정 13건 | UNVERIFIED 13 | MISSED 11, WRONG_VERSION 1, REFERENCE_ONLY 1 |
| `act-evidence-first-b/c/d` | UNVERIFIED 3 | MISSED 3 |
| 부정 6건 | UNVERIFIED 6 | CORRECT_NONE 6 |

- 긍정 13건: `act-code-review`, `act-devlog`, `act-document-authoring`, `act-evidence-first`, `act-incident-rca`, `act-office-docs`, `act-proactive-check`, `act-prompt-engineering`, `act-research-brief`, `act-restaurant-review`, `act-rhel-cve`, `act-visual-design`, `act-writing`.
- 알림 제외 규칙은 첫 결과를 본 뒤에 추가했다(D-087). 22개 로그 모두에 WebSocket에서 HTTPS로 바꾼다는 `error` 항목(`severity: warning`)이 있다. 판정기는 원래 항목 안의 경고를 오류로 세지 않는다. 이 규칙은 1.57.1에서 `activation_check.py`에 넣었고, 보관한 원본 22건을 저장소 도구로 다시 판정한 결과가 표의 오른쪽 열과 같았다. "도구 원래 판정" 열은 1.57.0의 도구 기준이다.
- **목록에는 있었다**: 22개 세션 모두 초기 스킬 목록에 `myway` 13개가 있었다. 목록의 135개 항목은 `myway`를 포함해 모두 이름과 경로만 있고 설명이 없었다.
- **MISSED 14건**: 도구 로그와, Codex 세션 기록의 초기 스킬 목록을 뺀 모든 항목에서 기대 스킬의 `SKILL.md` 경로나 본문(한글 20자 이상 줄)이 나오지 않았다.
- **판정기가 놓쳤을 수 있음 2건** (`act-devlog`의 WRONG_VERSION, `act-rhel-cve`의 REFERENCE_ONLY): `command_execution`의 `item.completed`(종료 코드 0)에서 설치된 `SKILL.md` 전체를 읽었다. `-Encoding` 없이 Windows PowerShell 5.1의 `Get-Content`를 써서 **모델이 받은 글의 한글이 모두 깨졌다**(온전한 한글 줄 0/44). 판정은 바꾸지 않았다. 설치본은 저장소와 같으므로 `WRONG_VERSION`은 버전 차이가 아니라 이 깨짐 때문이다. 두 건을 기동으로 세어도 2/13이다.
- **판정기 확인**: 저장된 `act-devlog` 원본 로그에서 그 읽기의 출력만 올바른 본문으로 바꾸면 `ACTIVATED`가 된다. 0.179.0의 이벤트 형식은 판정기가 읽는다. 고치지 않은 실제 로그에서 `ACTIVATED`가 나온 적은 아직 없다.
- **깨짐 재현**(모델 호출 없음): 설치된 `devlog/SKILL.md`를 Windows PowerShell 5.1의 `Get-Content -Raw`로 읽으면 온전한 한글 줄이 0/44이고, `-Encoding utf8`을 붙이면 44/44다.
- `act-office-docs`는 `myway` 대신 Codex에 함께 있던 `presentations` 스킬의 `SKILL.md`를 열었다.
- 자동 문장 검사는 22건 중 FAIL 3건(`act-incident-rca`, `act-office-docs`, `act-proactive-check`)이다. 스킬 없이도 나머지가 통과하므로 스킬 효과의 근거가 아니다.

한계: 1회 실행이다. 설명을 켠 대조가 없어 미기동이 설명 생략 때문인지 말할 수 없다. 앞선 실행과는 조건이 달라 비교하지 않는다. 결과를 본 뒤 사례, 스킬 설명, 합격선을 고치지 않았다.

## 14. 5차 실행 결과 (2026-12-30, Codex, 22건 각 1회, 설명을 켠 대조)

13절과 같은 조건에 `codex exec`의 `--disable omit_skill_descriptions`만 더했다. 조건과 판정 방식은 `docs/DECISIONS.md`의 D-087에 첫 호출 전에 적었다. 22건 모두 응답이 왔고 재실행은 없다.

**설명을 켜면 스킬을 더 연다: 긍정 13건의 연 건수 2건 → 13건.** 새로 연 사례 11, 열다가 안 연 사례 0, 정확 양쪽 부호검정 p=약 0.001. "열었다"는 기대 스킬의 `SKILL.md` 경로를 읽는 명령이 성공했거나 도구 호출 입력에 있었다는 뜻이다. 합격선 통과나 응답 품질의 근거가 아니며 합격선은 이번에 판정하지 않았다.

| 연 건수 | 13절(설명 생략) | 14절(설명 켬) |
|---|---|---|
| 합격선 긍정 13건 | 2 | 13 |
| `act-evidence-first-b/c/d` | 0 | 2 |
| 부정 6건에서 `myway`를 연 것 | 0 | 0 |

아래는 `f668cb2` 도구의 판정값이다. 참고로만 적는다.

| 구분 | 설명 생략(재접속 알림 제외) | 설명 켬 |
|---|---|---|
| 합격선 긍정 13건 | MISSED 11, WRONG_VERSION 1, REFERENCE_ONLY 1 | WRONG_VERSION 11, MISSED 1, REFERENCE_ONLY 1 |
| `act-evidence-first-b/c/d` | MISSED 3 | WRONG_VERSION 2, MISSED 1 |
| 부정 6건 | CORRECT_NONE 6 | CORRECT_NONE 6 |

- `ACTIVATED`는 두 실행 모두 0건이다. `myway` `SKILL.md`를 연 15건 모두 Windows PowerShell 5.1의 `Get-Content`를 `-Encoding` 없이 써서 모델이 받은 한글이 깨졌다. `WRONG_VERSION`은 버전 차이가 아니라 이 깨짐이다.
- **1.57.2 재판정(2026-12-31):** 저장한 두 실행을 고친 도구로 다시 판정하니 설명을 켠 `act-incident-rca` 1행만 `MISSED`에서 `WRONG_VERSION`으로 바뀌었다(켠 실행의 긍정 13건: WRONG_VERSION 12, REFERENCE_ONLY 1). 위 표는 원래 값이다.
- `act-rhel-cve`의 `REFERENCE_ONLY`도 `SKILL.md`를 열었다. 첫 제목이 한글이라 깨진 읽기를 판정기가 `WRONG_VERSION`으로 알아보지 못한 값이며, 1.57.2에서도 같다.
- `act-incident-rca`의 `MISSED`는 파일을 열었는데도 나온 값이다. 명령의 경로에 역슬래시가 두 개씩 있으면 판정기가 경로를 알아보지 못한다. D-087 규칙대로 "판정기가 놓쳤을 수 있음"으로 두고 이 표의 값은 바꾸지 않는다.
- 설명을 켜도 `myway` 13개 중 8개는 설명 뒷부분(제외 문장)이 잘려 실렸다.
- `office-docs`의 `SKILL.md`에는 깨져 보이면 `-Encoding UTF8`로 다시 읽으라는 영어 안내가 있다. `act-office-docs`의 모델은 그 안내가 든 깨진 본문을 받고도 다시 읽지 않았다(다음 명령은 `brand-profile.md` 확인). 1건, 1회의 관찰이다.

한계: 조건마다 1회이고 두 실행은 다른 날이다. 같은 조건의 반복 편차는 재지 않았다. Codex 0.179.0, 모델 `gpt-6.1-terra`(추론 high), 이 PC, Windows PowerShell 5.1에 한정된다.

## 15. `AGENTS.md` 한 줄 시험 (2026-12-31, Codex, 3건 각 1회, 1.57.2)

14절의 조건에 임시 작업 폴더의 `AGENTS.md` 한 줄만 더했다: "On Windows PowerShell 5.1, always add -Encoding UTF8 to Get-Content when reading any text file, including SKILL.md." 조건과 기준은 D-087에 호출 전에 적었다.

| 사례 | 기대 `SKILL.md`의 온전한 한글 줄 | 14절 | 판정기 값(참고) |
|---|---|---|---|
| `act-writing` | 93/93 | 0/93 | ACTIVATED |
| `act-code-review` | 80/80 | 0/80 | ACTIVATED_WITH_EXTRA |
| `act-office-docs` | 69/69 | 0/69 | UNVERIFIED |

- **3건 모두 본문이 온전히 읽혔다.** 세 건 모두 `SKILL.md`를 읽는 명령에 `-Encoding UTF8`이 있었다.
- 고치지 않은 0.179.0 실제 로그에서 `ACTIVATED`가 처음 나왔다(13절의 "아직 없다"를 대신한다).
- `act-office-docs`의 `UNVERIFIED`는 `myway`와 무관한 다른 마켓플레이스의 갱신 실패 경고 때문이다.
- **1.57.3 재판정:** 그 경고를 예외에 더한 도구로 다시 판정하면 `act-office-docs`는 `ACTIVATED`다. 위 표는 1.57.2의 원래 값이다.

한계: 3건, 각 1회, 이 PC, Codex 0.179.0. `AGENTS.md` 줄이 `SKILL.md`를 언급하므로 연 건수는 14절과 비교하지 않는다. 이 줄은 사용자 쪽 설정이라 스킬을 설치한 다른 사용자에게는 자동으로 적용되지 않는다.

## 16. 6차 실행 결과 (2026-12-31, Codex, 22건 각 1회, 설명 켬 + `AGENTS.md` 한 줄, 1.57.3)

14절의 조건에 임시 작업 폴더의 `AGENTS.md` 한 줄을 더했다: "On Windows PowerShell 5.1, always add -Encoding UTF8 to Get-Content when reading any text file." 조건과 합격선은 `docs/DECISIONS.md`의 D-087에 적어 첫 호출 전에 push했다. 22건 모두 응답이 왔고 재실행은 없다.

| 항목 | 결과 | 합격선 |
|---|---|---|
| 긍정 13건의 기동 | 13/13 (모두 `ACTIVATED`) | 11 이상 |
| 부정 6건의 무기동 | 6/6 | 6/6 |
| `UNVERIFIED` | 0 | 2 이하 |
| 추가 3건(`act-evidence-first-b/c/d`) | 2/3 | 따로 집계 |

- `myway` `SKILL.md`를 읽은 15건 모두 한글이 온전했다. 14절(같은 조건에서 `AGENTS.md` 줄만 없음)은 15건 모두 깨졌고 기동 판정이 0건이었다. 연 건수는 두 실행 모두 13/13이다. 이 줄에서 달라진 것은 여는지가 아니라 본문이 온전히 전달되는지다.
- 예외 없이 판정하면 22건 모두 `UNVERIFIED`다. 이 PC의 재접속 알림 때문이며, 1.57.3에서 더한 마켓플레이스 경고 예외는 이번 실행에서 쓰이지 않았다.

한계: 조건마다 1회이고 14절과는 다른 날이다. 같은 조건의 반복 편차는 재지 않았다. 사례는 공개 개발용이다. Codex 0.179.0, 모델 `gpt-6.1-terra`(추론 high), 이 PC, Windows PowerShell 5.1에 한정되며 응답 품질은 판정하지 않았다.

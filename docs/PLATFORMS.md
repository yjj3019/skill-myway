# 플랫폼 지원 현황

기준일 2026-11-01. 공식 문서로 확인한 내용과 확인하지 못한 내용을 구분한다. 설치·호출의 실제 동작은 [검증 현황](VERIFICATION.md)에 따로 적는다.

## 자동 선택과 플랫폼 차이 갱신 (2026-12-28, 1.57.0)

아래 항목이 이 문서의 이전 "자동 선택 미검증" 칸보다 우선한다.

- Claude Code: 2.1.332에서 긍정 기동 11/12, 부정 무기동 6/6([자동 기동 시험](SKILL-ACTIVATION-TEST.md) 12절, 1.34.0, 1회).
- Codex: codex-cli 0.172.0에서 긍정 12/12, 부정 6/6(같은 문서 7절, 2026-11-25, 1회). **이 결과는 지금의 Codex에 옮기지 않는다.**
  - [Codex 스킬 문서](https://learn.chatgpt.com/docs/build-skills?surface=cli)에 따르면 0.176.0부터 초기 스킬 목록에는 기본으로 이름과 위치만 들어가고 설명이 빠진다. `[features]`의 `omit_skill_descriptions = false`로 되돌릴 수 있다. 0.179.0에서 로그인 없는 임시 `CODEX_HOME`의 `config.toml`에 이 설정을 넣으면 시험용 스킬의 설명이 입력에 실리고, 빼면 실리지 않았다(`codex debug prompt-input`, 모델 호출 없음, 2026-12-31).
  - 이 환경의 codex-cli 0.179.0에서 `codex features list`가 `omit_skill_descriptions stable true`를 냈다. 이 상태에서 22건을 1회 실행했고 판정기가 센 기동은 0건이다. 긍정 기동 미달로 확정했다(Codex 0.179.0 기본 설정, 이 PC, 1회, [자동 기동 시험](SKILL-ACTIVATION-TEST.md) 13절).
  - 설명을 켠 상태(`--disable omit_skill_descriptions`)에서 같은 22건을 1회 실행하니 긍정 13건의 `SKILL.md`를 연 건수가 2건에서 13건이 됐다. 판정기 기준 기동은 여전히 0건이며 이 실행에서는 합격선을 판정하지 않았다(같은 문서 14절, 2026-12-30). 합격선은 아래 `AGENTS.md` 한 줄을 더한 실행에서 판정했다.
  - 설명을 뺀 실행(13절)의 2건에서, 이 PC(`pwsh`가 PATH에 없는 한글 Windows)의 Codex가 `SKILL.md`를 `-Encoding` 없이 `Get-Content`로 읽어 한글이 깨졌다. 로컬에서 재현했다. 설명을 켠 실행에서는 `SKILL.md`를 연 15건 모두 깨졌다. 작업 폴더의 `AGENTS.md`에 `-Encoding UTF8`을 지시하는 한 줄을 둔 3건은 모두 온전히 읽었다(같은 문서 15절, 2026-12-31, 각 1회). 다른 환경은 확인하지 않았다.
  - 설명을 켜고 작업 폴더의 `AGENTS.md`에 한 줄(파일을 `-Encoding UTF8`로 읽으라는 지시)을 둔 상태로 22건을 1회 실행하니 합격선(긍정 11/13 이상, 부정 6/6, `UNVERIFIED` 2건 이하)을 충족했다. 긍정 13/13, 부정 6/6, `UNVERIFIED` 0건이었고 읽은 `SKILL.md`의 한글이 모두 온전했다(2026-12-31, [발동 점검](SKILL-ACTIVATION-TEST.md) 16절). Codex 0.179.0, PC 1대, 1회의 결과다.
- Grok Build: 자동 선택은 미검증이다. [xAI 문서](https://docs.grok.com/build/features/skills-plugins-marketplaces)는 `model`·`effort`·`license`·`compatibility`를 받기만 하고 적용하지 않으며 `allowed-tools`가 도구를 허용하거나 제한하지 않는다고 적는다. 실행해 확인하지 않았다.
- 1.34.0 뒤에 추가한 `restaurant-review`·`proactive-check`는 위 두 실행에 들어 있지 않다.

## 1.15.0 보완 확인 (2026-11-11)

- Claude Code 2.1.319: 마켓플레이스와 플러그인 매니페스트 검증 통과, 아이콘 누락 경고. 이후 로그인 상태와 실제 모델 호출을 확인했다. 전체 스킬의 실제 로드·품질은 별도 검증이 필요하다.
- Codex CLI 0.167.1: 공개 가상 평가를 실행했다. 스킬 로드 이벤트가 없는 경우 실제 선택은 미확인이다.
- Grok Build 1.0.77: 공식 배포 바이너리를 임시 환경에서 검증했다. 플러그인 매니페스트는 통과했다. 평가기가 만든 임시 폴더는 신뢰하지 않으면 프로젝트 스킬이 탐색되지 않았고, `--trust`를 지정한 경우 이 저장소의 9개 스킬이 프로젝트 스킬로 탐색됐다. 인증이 없어 모델 호출·실제 스킬 로드는 미검증이다.
- Grok의 `--trust`는 평가기가 직접 만든 임시 폴더에만 쓰며 네트워크 또는 OS 격리를 보장하지 않는다. 실제 모델 비교나 세 플랫폼 모두의 기능 동등성을 이 점검만으로 주장하지 않는다.

## 단계별 점검 매트릭스 (1.22.0 작업 트리)

플랫폼별로 한 줄씩 단계(설치 → 발견 → 자동 선택 → 본문·참조 파일 로드 → 산출물 → 갱신)마다 버전·OS와 확인 상태를 기록한다. 채우지 않은 셀은 미검증으로 둔다. 아래 행은 이 문서의 기존 기록에서 옮긴 현황이며, 각 셀은 해당 기록의 확인 범위를 넘지 않는다.

| 플랫폼 | 버전·OS | 설치 | 발견 | 자동 선택 | 본문·참조 파일 로드 | 산출물 | 갱신 |
|---|---|---|---|---|---|---|---|
| Claude Code | 2.1.319 외 기록 | 1.5.0 격리 설정에서 설치 성공 | 마켓플레이스 검증 통과 | 미검증 | 모델 호출 미검증(참조 파일 접근 미검증) | 일부(공개 사례) | 확인(1.5.0~1.5.2) |
| Codex | 0.167.1 | 1.5.0 격리 환경에서 설치 성공 | 스킬 인식 확인 | 미검증 | 1.5.0 일부 공개 사례 확인 | 일부 | 재설치 방식 확인(1.5.1→1.5.2) |
| Grok Build | 1.0.77 | 격리 설치 확인 | 프로젝트 스킬 탐색 확인(`--trust`) | 미검증 | 모델 호출·로드 미검증 | 미검증 | `grok plugin update` 확인(1.5.0→1.5.1) |
| Claude 앱·Grok Bot·ChatGPT Skills | 계정·앱 버전 차이 | 미확인 | 미검증 | 미검증 | 미검증 | 미검증 | 미검증 |

- 위 셀은 자동 검사·문서 확인과 기존 기록 한정이며, 모든 플랫폼 동일 동작의 증거가 아니다.

## 요약

| 플랫폼 | 배포 방식 | 문서 확인 | 실제 동작 |
|---|---|---|---|
| Claude Code | 마켓플레이스 + 플러그인 | 공식 문서 확인 | 1.5.0 격리 설정에서 설치 성공 |
| Claude 앱 | 스킬 ZIP 업로드 | 미확인(계정·앱 버전 차이) | 미검증 |
| Codex | 마켓플레이스 + 플러그인 + 스킬 | 공식 문서 확인 | 1.5.0 격리 환경에서 설치 성공 |
| Grok Build | Claude Code 형식 호환 + 스킬 디렉터리 | 공식 문서 확인 | 1.5.0 격리 홈에서 설치 성공, 스킬 6개 인식 |
| Grok Bot | 대화에서 스킬 저장 | 공식 문서 확인 | 미검증 |
| ChatGPT Skills | 스킬 ZIP 업로드 | 미확인 | 미검증 |

## Claude Code

- 마켓플레이스 파일: `.claude-plugin/marketplace.json` (필수 필드 `name`, `owner`, `plugins`)
- 플러그인 매니페스트: `plugins/myway/.claude-plugin/plugin.json`
- 스킬: `plugins/myway/skills/<이름>/SKILL.md`
- 설치: `/plugin marketplace add <저장소>` 후 `/plugin install myway@skill-myway`
- 확인한 공식 문서: 마켓플레이스·플러그인 매니페스트 참조, 스킬 안내
- 확인하지 못한 것: 대화 중 실제 호출, Claude 앱 업로드 화면과 한도

## Codex

- 마켓플레이스 파일: `.agents/plugins/marketplace.json`
- 플러그인 매니페스트: `plugins/myway/.codex-plugin/plugin.json` (스킬 경로 `./skills/`, UI용 `interface`)
- 스킬: `plugins/myway/skills/<이름>/SKILL.md`, 스킬별 `agents/openai.yaml`은 표시용
- 설치: `codex plugin marketplace add <저장소>` 후 `codex plugin add myway@skill-myway`
- 로컬 경로 마켓플레이스는 `codex plugin marketplace upgrade`가 git 전용이라 동작하지 않는다. 새 버전을 받으려면 경로를 다시 추가하고 `codex plugin add`를 다시 실행한다(1.5.1 → 1.5.2 재설치 확인).
- 확인한 공식 문서: 플러그인 패키징 안내, Codex 스킬 안내
- 확인하지 못한 것: 대화 중 실제 호출, `interface` 필드 전체 검증

## Grok Build

- 스킬 탐색 경로: `./.grok/skills/`, `~/.grok/skills/`, 활성 플러그인의 `skills/`, `config.toml`의 추가 경로
- Claude Code 호환: Grok은 Claude Code의 마켓플레이스·플러그인·스킬·지침 파일을 별도 설정 없이 읽는다. 따라서 이 저장소의 Claude Code 설치 경로를 그대로 쓸 수 있다.
- `AGENTS.md` 계열 지침과 `~/.agents/skills/`도 함께 읽는다.
- `.grok-plugin/marketplace.json`은 Grok 마켓플레이스 색인으로 쓰인다(격리 설치로 확인). `.claude-plugin/` 등가 형식도 읽는다.
- 로컬 폴더를 마켓플레이스로 추가하면 등록 이름이 **폴더명**이 된다(JSON name이 아니다). 이때는 `grok plugin install myway --trust`처럼 이름을 생략한다. 갱신은 `grok plugin update`이며 1.5.0 → 1.5.1 반영을 확인했다.
- 확인한 공식 문서: Skills, Plugins & Marketplaces
- 확인하지 못한 것: 대화 중 실제 호출

## Grok Bot

- 파일 설치가 아니라 대화에서 스킬을 저장하는 방식이다. 스킬 내용(규칙·입력·검증·승인 경계)을 주고 "이 과정을 스킬로 저장해 달라"고 요청한다.
- 팀 기능이 있으면 스킬을 게시(publish)해 공유할 수 있다.
- 확인한 공식 문서: Skills and routines
- 확인하지 못한 것: 실제 저장·호출

## Claude 앱·ChatGPT Skills

- `python3 scripts/package_skill.py --skill <이름>`으로 업로드용 ZIP을 만든다. ZIP 안에는 `<이름>/SKILL.md`와 `references/`가 들어간다.
- 업로드 메뉴와 글자·파일 한도는 계정·앱 버전에 따라 다르므로 공식 문서로 확정하지 못했다. 화면에 해당 메뉴가 없으면 대화에 스킬 내용을 붙여 임시로 쓸 수 있다.
- 확인하지 못한 것: 실제 업로드와 적용

## 공식 문서

- Claude Code 마켓플레이스 참조: https://code.claude.com/docs/en/plugins/marketplace-reference
- Claude Code 스킬: https://code.claude.com/docs/en/skills
- Claude Code 플러그인 매니페스트: https://code.claude.com/docs/en/plugins/manifest-reference
- OpenAI Codex 플러그인 패키징: https://developers.openai.com/plugins/build/plugins
- Grok Build Skills, Plugins & Marketplaces: https://docs.x.ai/build/features/skills-plugins-marketplaces
- Grok Bot 스킬과 루틴: https://docs.x.ai/grok-bot/skills-routines-and-automations

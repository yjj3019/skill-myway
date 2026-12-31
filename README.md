# skill-myway

> **English**: [README.en.md](./README.en.md)

한국어 글쓰기, 업무 문서, 보안 분석, 개발 이력, 장애 원인 분석, 코드 리뷰, 프롬프트 설계, 자료 조사, 식당 평가, 근거 우선 검토, 능동 점검을 위한 개인 스킬 모음입니다. 스킬 본문은 한 벌이고, Claude Code·ChatGPT(Codex)·Grok Build가 같은 `SKILL.md`를 읽습니다. Grok Bot에서는 대화에서 스킬로 저장해 씁니다.

## 스킬

| 스킬 | 주요 기능 |
| --- | --- |
| `writing` | 한국어 블로그·기술 기고·게시글·업무 문서 작성과 편집. 개인정보 점검과 실행 환경별 보정 포함. 편집 전후 수치·코드·명령·URL 자동 대조 |
| `document-authoring` | 기술 문서·매뉴얼·가이드·보고서의 구조, 근거 및 독자 관점 검토. 코드 블록·표·링크·절차 요소 검사기 포함 |
| `visual-design` | 웹 화면·대시보드·시각 자료의 설계, 접근성 및 화면 검증, 참고 화면 대조, 애니메이션·영상·GIF 확인. CSS 색 대비 계산기 포함 |
| `office-docs` | PPTX·DOCX·XLSX 작성 규격, 장문 DOCX 빌드, HWP/HWPX 원문 읽기. PPTX 기하·양식 잔여 문구·차트 데이터 검사기 포함 |
| `rhel-cve` | Red Hat 자료를 바탕으로 Confluence용 한국어 Markdown CVE 리포트 작성: 단건 `CVE-ID_리포트.md`, 다건/RHSB 통합, 명시적 다건 요약, 파일 없는 영향도 검증 답변 지원. 지정한 xlsx·표·열 구성 우선, 웹 자료 기준에 Red Hat MCP는 교차 확인용, RPM EVR 비교기 포함 |
| `devlog` | Notion에 개발 이력 기록. 연결되지 않으면 `SESSION_LOG.md`에 기록 |
| `incident-rca` | 장애·오류 원인 분석, 타임라인·가설·근거 분리, 재발 방지 대책 정리. 보고서 내부 모순 검사기 포함 |
| `code-review` | 코드 변경 리뷰와 테스트 약화 점검, 기존 코드의 기능 구현·버그 수정과 호출 경로 검증, 기준 구현과 똑같이 옮기기·대조(대조 실행기 포함), 원인 추적과 회귀 테스트 |
| `prompt-engineering` | 프롬프트 구조화·검토·평가 케이스 설계, 반복 평가 도구, SKILL.md 형식·제한 검사기 |
| `research-brief` | 출처 등급과 기준일을 밝힌 조사·리서치 브리프. 인용 주소와 열람 기록 대조기 포함 |
| `restaurant-review` | 한국 식당·카페·주점 평가: FORKPIN으로 지점·영업 상태 확정, 공공 기록·전문 가이드·인증 리뷰 등급별 교차 확인, 미확인 표기 |
| `proactive-check` | 맡긴 대상을 살펴 알릴 것만 먼저 보고하고 제안, 실행은 승낙 후. 예약은 호스트 기능이 담당 |
| `evidence-first` | 근거 우선 검토: 완료 증거, 지침 충돌·노후 판정, 독립 확인. 보고서 인용 위치 검사기 포함 |

## 설치

### Claude Code

```text
/plugin marketplace add yjj3019/skill-myway
/plugin install myway@skill-myway
```

명령줄에서는 `claude plugin marketplace add ./`처럼 마켓플레이스 경로를 `./`로 시작해야 합니다. 갱신은 `/plugin marketplace update skill-myway`입니다.

### Codex

```sh
codex plugin marketplace add yjj3019/skill-myway
codex plugin add myway@skill-myway
```

갱신은 `codex plugin marketplace upgrade skill-myway`, 제거는 `codex plugin remove myway@skill-myway`입니다. 설치 뒤 앱을 다시 시작하고 `codex plugin list`로 버전을 확인합니다.

**스킬 설명 켜기.** [Codex 스킬 문서](https://learn.chatgpt.com/docs/build-skills?surface=cli)에 따르면 0.176.0부터 초기 스킬 목록에는 이름과 위치만 들어가고 설명이 기본으로 빠집니다. 설명을 실으려면 `~/.codex/config.toml`에 다음을 넣고 Codex를 다시 시작합니다. `[features]` 표가 이미 있으면 그 안에 줄만 더합니다. 설치한 모든 스킬의 설명이 실리므로 초기 입력이 늘어납니다.

```toml
[features]
omit_skill_descriptions = false
```

측정 범위는 codex-cli 0.179.0, 한글 Windows PC 1대, 조건마다 1회입니다. 긍정 요청 13건에서 해당 스킬의 `SKILL.md`를 연 건수가 설명을 뺀 상태 2건, 켠 상태 13건이었습니다. 측정은 실행 옵션 `--disable omit_skill_descriptions`로 했고, `config.toml` 방법은 같은 버전에서 설명이 목록에 실리는 것까지 확인했습니다. 연 것이 본문이 온전히 전달됐거나 답이 좋아졌다는 뜻은 아닙니다. 이 PC의 Windows PowerShell 5.1에서는 읽은 한글이 깨졌습니다. 긴 설명은 켜도 뒷부분이 잘립니다.

**한글 Windows에서 PowerShell 7 없이 쓰는 경우.** Windows PowerShell 5.1로 한글 파일을 깨뜨려 읽는 것을 피하려면 `~/.codex/AGENTS.md`에 아래 한 줄을 그대로 넣고 Codex를 다시 시작합니다. 파일이 이미 있으면 덮어쓰지 말고 끝에 더합니다. 내용이 있는 `~/.codex/AGENTS.override.md`가 있으면 Codex는 `AGENTS.md` 대신 그 파일을 읽으므로 거기에 더합니다.

```text
On Windows PowerShell 5.1, always add -Encoding UTF8 to Get-Content when reading any text file.
```

설명을 켜고 이 줄을 넣은 1회 측정(codex-cli 0.179.0, PC 1대)에서 긍정 요청 13건은 모두 해당 스킬이 기동했고(13/13), 부정 요청 6건은 어떤 스킬도 기동하지 않았습니다(6/6). 읽은 `SKILL.md`의 한글은 모두 온전했습니다. 모델을 실행해 확인한 위치는 작업 폴더의 `AGENTS.md`이고, 사용자 수준 파일은 모델 입력에 실리는 것까지만 확인했습니다. 응답 품질은 판정하지 않았습니다.

### Grok Build

Grok Build는 Claude Code의 마켓플레이스·플러그인·스킬 형식을 그대로 읽습니다. Claude Code에 플러그인을 설치했다면 추가 작업이 없습니다.

```sh
grok plugin marketplace add yjj3019/skill-myway
grok plugin install myway@skill-myway --trust
```

로컬 폴더를 마켓플레이스로 추가하면 마켓플레이스 이름이 폴더명이 됩니다. 이때는 `grok plugin install myway --trust`처럼 이름을 생략하거나 `myway@<폴더명>`을 씁니다. 갱신은 `grok plugin update`입니다.

플러그인 없이 스킬만 쓰려면 아래 설치 스크립트로 `~/.grok/skills`에 복사합니다.

### Grok Bot

파일 설치가 아니라 대화에서 스킬을 저장하는 방식입니다. `SKILL.md` 내용을 한 번에 주고, 다음처럼 요청합니다.

> 이 지침을 `writing` 스킬로 저장해 줘. 입력, 검증 방법, 승인 경계를 함께 적어 줘.

팀 기능이 있으면 스킬을 게시(publish)해 공유할 수 있습니다. 저장 동작은 계정·앱 화면에 따라 다를 수 있으니 목록에서 확인합니다.

### Claude 앱·ChatGPT Skills

업로드용 ZIP을 만든 뒤 앱의 Skills 메뉴에서 설치합니다.

```sh
python3 scripts/package_skill.py --skill writing
```

`dist/myway-writing-<버전>.zip`이 생기고, ZIP 안에 `<스킬이름>/SKILL.md`, 라이선스 본문과 해당 스킬의 `references/`가 들어갑니다. 업로드 메뉴와 한도는 계정·앱 버전에 따라 다릅니다.

같은 이름의 ZIP이 이미 있으면 덮어쓰지 않고 실패합니다. 새 출력 디렉터리를 지정해 생성하세요.

### 스킬 직접 설치

```sh
python3 scripts/install_skills.py --target all          # Claude Code·Codex·Grok Build
python3 scripts/install_skills.py --target claude       # ~/.claude/skills
python3 scripts/install_skills.py --target grok         # ~/.grok/skills
python3 scripts/install_skills.py --dest <경로>         # 원하는 위치
```

복사 설치를 갱신할 때는 저장소를 갱신한 뒤 `python3 scripts/install_skills.py --target codex --force`를 실행합니다. 기본 설치는 기존 이름을 건너뛰며, `--force`는 이름이 같은 스킬 디렉터리 전체를 교체하되 이전 설치(로컬 수정과 추가한 파일 포함)를 설치 폴더 안의 숨김 폴더 `.myway-backups/<시각>/<스킬>`에 옮겨 보존하고 그 경로를 출력합니다. 복구할 때는 보존된 디렉터리를 원래 위치로 복사합니다. `--link` 설치는 저장소를 가리키므로 pull한 내용이 바로 적용됩니다. 링크 설치를 복원하려면 원래 저장소 버전에서 `--link --force`로 다시 연결합니다.

갱신 후 `python3 scripts/doctor.py --platform codex`로 CLI와 기본 직접 설치 경로의 스킬 본문을 확인합니다(마켓플레이스 플러그인 설치 기록이 있으면 스킬 설치로 보고, `--platform` 없이 실행하면 CLI도 스킬도 없는 플랫폼은 '해당 없음'으로 건너뜁니다). `--dest`로 설치했다면 지정한 폴더의 `<스킬명>/SKILL.md`를 확인합니다. 에이전트를 재시작해 원하는 스킬을 불러옵니다.

## 플랫폼별 읽는 경로

| 플랫폼 | 마켓플레이스 | 플러그인 매니페스트 | 스킬 경로 |
| --- | --- | --- | --- |
| Claude Code | `.claude-plugin/marketplace.json` | `plugins/myway/.claude-plugin/plugin.json` | `plugins/myway/skills/<이름>/SKILL.md` |
| Codex | `.agents/plugins/marketplace.json` | `plugins/myway/plugin.json`(canonical), `.codex-plugin/plugin.json`(호환) | `plugins/myway/skills/` |
| Grok Build | `.grok-plugin/marketplace.json`(Claude 형식도 호환) | `plugins/myway/plugin.json`(선택) | `~/.grok/skills`, `~/.agents/skills`, 플러그인 `skills/` |

자세한 요구사항과 확인하지 못한 항목은 [플랫폼 지원 현황](docs/PLATFORMS.md)에 있습니다.

## RHEL CVE 리포트

`rhel-cve`는 CVE ID 하나 또는 Red Hat CVE URL로 단건 Markdown 리포트를 만들고, 여러 CVE/RHSB는 한 파일로 통합합니다. 사용자가 요약 목록을 명시하면 다건 요약 모드를, 단순 영향 질문이면 파일 없는 대화 답변 모드를 유지합니다. xlsx·표·열 구성을 지정하면 그 형식이 리포트 기본 형식보다 우선합니다. 단건·통합 리포트는 스킬에 든 `scripts/check_report.py`(`plugins/myway/skills/rhel-cve/` 아래)로 제목·파일명·고정 섹션·패키지 표 구조를 검사합니다. 검사는 Red Hat 사실이나 출처의 진위를 확인하지 않습니다.

예시와 테스트 입력은 예약된 가상 식별자를 사용합니다. 외부 Red Hat·EPSS·CISA KEV 조회 결과의 최신성은 실제 요청 때 별도로 확인해야 합니다. HTTP 접근 실패·대체 소스·범위 축소·미확인은 리포트에 밝혀야 합니다.

## 평가와 산출물 검사

`python3 scripts/run_eval.py --help`는 평가 모드를 안내합니다. 실제 모델 평가는 호출 또는 시간 예산이 필요합니다. Codex `workspace-write` 설정은 OS/VM 격리나 네트워크 차단 증거가 아닙니다. 평가 summary에 스킬 로드 이벤트가 없으면 스킬 선택은 미확인으로 남습니다.

여러 형식의 제작·평가와 제한된 반복에 대한 적용 범위는 [통합 제작·평가 가이드](docs/archive/GROWTH-WORKFLOW-2026-11-11.md)에 있습니다. 안내에 언급된 외부 실행기나 자동 복구가 이 저장소에 구현됐다는 뜻은 아닙니다.

M-2(실행 기반 코딩 평가)의 호출·채점 도구(`scripts/m2_run.py`, `scripts/m2_grade.py`)는 [M-2 계획](docs/M2-PLAN.md)의 준비 단계이며, 실제 사례와 모델 호출은 아직 없습니다. 채점기는 채점 장비에서 단독으로 돌며 Python 3.9 이상이면 되고, 일회용 Podman 컨테이너로 돌리는 래퍼(`scripts/m2_grade_container.py`)와 그 점검용 더미 사례 생성기(`scripts/m2_make_dummy.py`)가 있습니다.

Python 요구 조건: 스킬이 포함한 스크립트(`plugins/myway/skills/*/scripts`)는 3.9 이상, 저장소 도구(`scripts/`, `tests/`)는 3.11 이상입니다(D-085). 테스트 의존성은 `python -m pip install -r requirements-test.txt`로 설치합니다. Grok 평가의 `--trust`는 실행기가 직접 만든 임시 폴더에만 적용되며 샌드박스가 아닙니다. Claude·Codex 추적과 시간 초과 시 부분 산출물에는 민감한 내용이 남을 수 있으므로 결과 폴더를 보호합니다.

Codex/Grok 평가에서 생성 Office 파일 검사도 요청하려면 `--inspect-artifacts`를 사용합니다. 격리 작업 폴더에서 캡처한 PPTX/DOCX/XLSX의 기본 구조, 압축 경로, 매크로 흔적과 외부 관계를 검사합니다. XLSX 계산 캐시·오류는 구조 검사와 분리합니다. 파일 구조 검사는 수식 기대값, 렌더링, 접근성, Excel/PowerPoint 호환성을 보증하지 않습니다.

## 브랜드 프로필

`office-docs`는 요청에서 제공된 값, 작업 디렉터리의 `brand-profile.md`, `~/.claude/myway/brand-profile.md`, 중립 기본값 순서로 브랜드 설정을 찾습니다. 프로필 양식은 [brand-profile.md](plugins/myway/skills/office-docs/references/brand-profile.md)에 있습니다. 조직 고유 값은 저장소에 두지 않습니다.

새 대형 DOCX/PPTX/XLSX와 장문 매뉴얼은 기본적으로 간결한 HTML 구성 미리보기를 먼저 보여주고 확인 후 파일을 만듭니다. 파일 생성 의사가 분명하거나 요청에 유형·범위·구성이 이미 구체적으로 담긴 경우, 읽기·검토, 단순 수정, 승인된 구성의 후속 생성은 재확인을 생략합니다. 미리보기는 본문 전체를 복제하지 않습니다.

## 함께 쓰는 스킬

제안서·RFP·장표 제작과 제출 검토는 [ProposalSkills](https://github.com/yjj3019/ProposalSkills)를 별도 플러그인으로 함께 씁니다. 이 저장소는 일상 글쓰기·문서·보안·장애 분석·코드 리뷰를 담당하고, 제안서 전용 콘텐츠·PPTX 빌드·제출 게이트는 ProposalSkills가 맡습니다. 두 저장소의 파일을 서로 복사하지 않습니다.

## 검증과 유지보수

```sh
python3 scripts/validate_repo.py                        # 구조·버전·민감 패턴 검사
python3 scripts/run_tests.py                            # 0건·skip을 실패로 처리
python3 scripts/package_skill.py --skill all            # 업로드용 ZIP 생성
```

검증기는 매니페스트, 버전 일치, 스킬 지침과 참조 파일, 스크립트 문법, 민감 패턴을 확인합니다. 저장소에 둘 수 없는 검사 용어는 `--terms 파일` 또는 `MYWAY_BANNED_TERMS_FILE` 환경변수로 전달하고 커밋하지 않습니다.

진행 중인 개선 계획과 단계별 상태는 [개선 계획](docs/IMPROVEMENT-PLAN.md)에, 과거의 개선 분석은 [개선 검토](docs/archive/IMPROVEMENT-REVIEW-2026-11-08.md)에 있습니다. 품질 기준은 [품질 기준](docs/QUALITY-BAR.md)에, 스킬 추가·수정 절차는 [스킬 작성 안내](docs/SKILL-AUTHORING.md)에 있습니다. 리뷰 심각도와 증거 기준은 [리뷰 계약](docs/REVIEW-CONTRACT.md)에, 스킬 변경의 품질 비교는 [스킬 평가](docs/EVALUATION.md)에 있습니다. 블라인드 비교 패킷은 `python3 scripts/blind_review.py --help`로, 가상·실제 평가는 `python3 scripts/simulate_eval.py`와 `python3 scripts/run_eval.py --help`로 실행합니다. 검증된 현재 범위와 남은 미검증 항목은 [검증 현황](docs/VERIFICATION.md)을 확인하세요. 과거 실행 결과는 [평가 결과](docs/archive/EVALUATION-RESULTS-2026-11-01.md)에 있습니다.

품질 체계의 영역별 측정 방법과 현재 측정 상태는 [성숙도 평가 기준](docs/MATURITY.md)(초안, 점수는 측정한 항목에만 매김)에 있습니다.

스킬을 수정할 때는 `VERSION`과 각 플랫폼 매니페스트의 버전을 함께 올리고, `CHANGELOG.md`와 `README.md`·`README.en.md`를 갱신합니다. 확인된 항목과 미검증 항목은 [검증 현황](docs/VERIFICATION.md)에 기록합니다.

## 라이선스와 출처

별도 표시가 없는 저장소 콘텐츠는 [Apache License 2.0](LICENSE)을 따릅니다. `document-authoring`과 `visual-design`은 각 스킬에 포함된 MIT 라이선스를 따릅니다. 다만 `visual-design/scripts`의 검사기는 해당 디렉터리에 포함된 Apache-2.0을 따릅니다. 과거 RHEL 유래 자료의 선행 권리와 공개 이력은 확인되지 않았으며, 의존성의 조건과 함께 [라이선스·출처 검토](docs/LICENSES.md)에서 확인할 수 있습니다.

기준은 `docs/DECISIONS.md`에, 재발 방지 교훈은 `docs/compound-log.md`에 남깁니다.

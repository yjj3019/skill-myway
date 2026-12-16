# 라이선스·출처 검토

## 2026-11-27 evidence-first 판정 계약과 검사기 작성

- 참고한 자료: ① 사용자의 별도 프로젝트 ProposalSkills(MIT, 소유자가 같음)의 응답 계약 검사기 `check_decision_answer.py`를 **읽기 전용으로** 열람했다(로컬 사본과 원격 `277afc8`의 일부). 그 저장소에는 어떤 쓰기도 하지 않았다. ② 사용자가 작성·정리한 Notion 검토안의 계약과 검사기 초안(작성: ChatGPT, 기록 시 미실행 초안으로 표시됨).
- 새로 쓴 것: `evidence-first/scripts/check_evidence_answer.py`, `references/answer-contract.md`, SKILL.md 2.1절, `tests/test_evidence_answer.py`. 계약 형식(JSON)과 검사 로직은 검토안의 설계를 바탕으로 이 저장소의 요구에 맞게 독립적으로 다시 작성했고(연쇄 오류 차단, 중복 키 거부, fixture 스키마 검증 등 변경), ProposalSkills의 코드·문장은 가져오지 않았다.
- 대조: 새 파일 4개를 ProposalSkills의 `check_decision_answer.py`(로컬 사본)와 공백 제외 40자 창으로 비교해 일치 0건을 확인했다. 처음에는 import 머리말, argparse 설정, 출력 반복문, `__main__` 가드의 관용구 4구간(40~165자)이 겹쳤고, 표현을 바꿔 0건이 됐다. 이 대조는 법적 판단이 아니며 의미·구조 유사성은 판정하지 못한다. Notion 검토안의 코드는 디스크에 없어 문자열 대조를 하지 않았다.
- 권리: 새 파일은 저장소 기본 라이선스(Apache-2.0)를 따른다. evidence-first는 별도 license 선언이 없다. 두 참고 자료의 소유자가 같으므로 제3자 권리 문제는 확인되지 않았으나, 이는 법률 의견이 아니다.
- NOT VERIFIED: ProposalSkills 전체 저장소·이력과의 대조(체커 한 파일만 대조), Notion 검토안 코드와의 문자열 대조.

## 2026-11-26 외부 디자인 자료 사용 관문 작성

- 열람 범위: 웹 검색 결과 요약 두 건(hugohe3/ppt-master, getdesign.md·DESIGN.md), GitHub API의 라이선스 메타데이터와 저장소 메타데이터, 그리고 한 스크립트의 환경 변수 관련 줄을 찾는 grep이다. 스크립트 내용은 저장소에도 임시 파일에도 저장하지 않았다. 이 저장소의 기존 기록 문서도 읽었다.
- 반영: `visual-design/references/external-design-sources.md`(신규), `visual-design/SKILL.md`의 포인터 한 줄, `office-docs/references/deck-evidence.md`의 규칙 한 줄. 외부 문장·코드·파일은 복사하지 않았다. 두 참고 요약은 영어였고 새 문장은 이 저장소의 요구에 맞춰 한국어로 독립 작성했다. 이름이 비슷한 AGPL-3.0 프로젝트는 어떤 부분에도 쓰지 않았다.
- 40자 연속 문자열 대조는 하지 않았다. 대조할 수 있는 자료가 영어 검색 요약뿐이고 새 문장은 한국어라 의미 있는 대조가 아니다. 원본 저장소 파일과는 대조하지 않았다.
- NOT VERIFIED: ppt-master의 LICENSE 원문과 파일별 권리, getdesign.md 카탈로그의 파일별 이용 허락, Google Labs DESIGN.md 사양 원문, 서드파티가 표시한 환경 변수 수집의 실제 동작. 저장소 수준 표시는 개별 파일의 권리를 확정하지 않는다.

## 2026-11-23 첨부 저장소 개념 대조

- 사용자가 첨부한 [mankidev/antialgorithm](https://github.com/mankidev/antialgorithm)과 [EL4CTEO/fast-anything](https://github.com/EL4CTEO/fast-anything), 기존 기록의 [addyosmani/agent-skills](https://github.com/addyosmani/agent-skills/tree/8c99fa36d90068c82d547f7c12a9d67a3e95f4ee)를 개념 검토했다. 세 저장소는 저장소 수준 MIT 표시다. 원문 문장·코드·예제는 복사하지 않고 이 저장소의 요구와 기존 구현에 맞게 재작성했다.
- 반영: 기각 기록 장부(`docs/REJECTED-SKILLS.md`)의 개념, 라우팅 신호·검증 방식의 일부 개념(항목별 반영 기록은 해당 문서와 `docs/DECISIONS.md` 참조). 반입하지 않은 항목은 `docs/REJECTED-SKILLS.md`에 이유를 남겼다.
- NOT VERIFIED — antialgorithm·fast-anything의 확인 커밋 고정과 파일별 라이선스 조건, 웹 문서 기반 주장의 재현. 저장소 수준 표시는 특정 파일의 권리나 재배포 허가를 확정하지 않는다.

## 배포 범위와 의존성 점검 (2026-11-19)

- 기본 라이선스는 루트 및 플러그인의 Apache-2.0이다. `document-authoring`과 `visual-design`은 자체 MIT 본문을 사용하며 `visual-design/scripts`의 검사기에는 그 하위 Apache-2.0 본문이 적용된다. 두 README에도 이 예외를 명시한다.
- `requirements-test.txt`의 Python 패키지는 별도 설치하는 테스트 의존성이다. 장문 Office 작업의 Node `docx`, LibreOffice 및 Poppler도 별도 설치한다. 저장소의 스킬 ZIP에 이 패키지 자체를 포함하지 않는다는 것과, 이를 묶어 재배포할 때 적용될 조건은 별개다.
- 실제 설치 환경에서 `python -m pip list`, `python -m pip show <패키지명>`, `npm ls --all` 및 각 패키지의 라이선스·고지를 확인한다. 버전이 고정되지 않은 패키지와 전이 의존성은 설치 시점에 달라질 수 있으므로 선언 파일만으로 목록이나 조건을 확정하지 않는다. 외부 바이너리를 함께 배포한다면 해당 버전과 배포물의 별도 고지도 확인한다.
- RHEL 자료의 현재 파일은 과거에 재작성했지만, 원본 미러·선행 권리와 공개된 과거 이력의 이용 허락은 여전히 확인되지 않았다. 권리자와 기여자, 원본 및 허락 범위를 확인하기 전까지 권리 문제가 해소됐다고 표시하지 않는다. 공개 이력이나 이미 전달된 복사본은 현재 파일을 바꿔도 바뀌지 않는다.

## 디자인 검토 도구 배포 (1.20.0)

저장소의 Apache-2.0 디자인 검사기를 visual-design의 scripts 폴더로 옮겨 PNG 계획 대조를 추가했다. 단독 스킬 ZIP에는 스킬 문서의 MIT LICENSE와 검사기에 적용되는 scripts/LICENSE(Apache-2.0 전문)를 함께 담는다.

## 안전 보강 (2026-11-17)

패키지 경로 검사, 목차 일치·재검증, 프로젝트 내부 임시 경로 및 테스트는 기존 프로젝트 코드와 사용자 요청을 바탕으로 작성했다. 외부 코드·자산·새 의존성은 추가하지 않았다. 이 기록은 과거 자료의 권리 확인이나 법률 의견을 대체하지 않는다.

## 문체·화면 검토 참고 (2026-11-17)

- 사용자가 제공한 비교 자료와 공개 저장소 설명을 검토했다. 확인한 저장소 기본 브랜치 커밋: [humanizer-ko](https://github.com/IsaacEryn/humanizer-ko/tree/b1562c26315b8d264d7830cd98d280e4d92333ea)(GitHub 저장소 수준 MIT 표시), [personal-skills](https://github.com/retieedra/personal-skills/tree/9eb003b628515f0d84aa811a59a473cbd04a8edd)(저장소 수준 라이선스 미확인), [Unslop](https://github.com/heydamir/unslop/tree/620163eedb3529d9cd23a3994ed8d287d06f760d)(CC BY 4.0 표시), [humanizer](https://github.com/blader/humanizer/tree/b48c832f0f809c1b5658edbb838c2521b72f2413)(MIT 표시). 저장소 수준 표시는 특정 파일의 권리나 전체 자산의 재배포 허가를 확정하지 않는다.
- 외부 원문·코드·예제·목록·이미지·글꼴·의존성은 가져오지 않았다. 사용자 요청과 기존 프로젝트 기준을 바탕으로 편집 절차와 가상 평가 사례를 새로 작성했다. 기존 라이선스와 과거 권리 미확인 범위는 그대로다. 신규 작성만으로 실질적 유사성이나 법적 무위험을 보장할 수 없으며 별도 법률 의견은 받지 않았다.
- CC BY 4.0은 이용 자체가 금지된 라이선스가 아니며 해당 조건을 충족하면 이용할 수 있다. 이번에는 외부 내용을 통합하지 않는 선택을 했다. 명시적 문자열 대조 도구 `scripts/check_edit_tokens.py`와 그 테스트는 사용자 제공 요구와 기존 프로젝트의 보호 대상 원칙에서 자체 작성했으며, 외부 도구의 코드·예제·출력 형식은 옮기지 않았다. 외부 자료를 살펴본 사람이 설계했으므로 독립된 클린룸 개발이라고 주장하지 않는다.

## 가상 원장 평가 시범 (2026-11-14)

`benchmarks/ledger-pilot/`의 과제·결함 기준 구현·공개 검사는 이번 작업을 위해 자체 작성한 가상 자료다. 외부 코드·데이터·자산·의존성을 옮기지 않았다. 기준 구현은 의도적으로 결함이 있으며 운영 코드가 아니다. 저장소의 기존 라이선스 및 과거 권리 미확인 범위는 변경하지 않는다.

## 장애 시간 경계 평가 (2026-11-14)

자체 작성한 가상 시간·영향 구간과 이 저장소의 기존 지침만 사용했다. 외부 소스·데이터·이미지·글꼴·의존성을 추가하지 않았고 기존 라이선스와 과거 권리 미확인 범위는 유지한다.

## 실측 반례 보강 (2026-11-14)

기존 프로젝트의 자체 가상 평가 결과에서 요구사항을 추출해 6개 스킬 지침과 7개 개발용 사례를 새로 작성했다. 외부 저장소 소스·문서·데이터·이미지·폰트·의존성은 새로 반입하지 않았다. 기존 라이선스 본문과 과거 권리관계의 미확인 범위는 유지한다. 이 기록은 법률상 무위험을 보증하지 않는다.

## 공통 워크플로 시뮬레이션 수정 (2026-11-14)

Windows 프로세스 수명 재설계에는 [Microsoft Job Objects](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects), [Python venv](https://docs.python.org/3/library/venv.html), [Python 실행 옵션](https://docs.python.org/3/using/cmdline.html)의 API 동작을 확인했다. `scripts/process_control.py`와 `scripts/windows_job.py`의 변경은 기존 프로젝트 코드와 요구에 맞춰 작성했으며 공식 문서의 원문·예제 코드를 가져오지 않았다.

`scripts/run_eval.py`, `scripts/simulate_eval.py`, `tests/test_process_control.py`와 신규 `tests/test_workflow_simulation.py`의 이번 변경은 현재 프로젝트의 입력·오류·산출물 계약에 맞춰 작성했다. 외부 저장소 코드·문장·데이터·템플릿·폰트·이미지·새 의존성을 도입하지 않았다. 기존 라이선스 본문·배포 고지·선행 권리 미확인 범위는 유지한다. 외부 원문의 단순 재서술로 이용 제한이 사라진다고 가정하지 않는다. 이 기록은 신규 차용 범위에 대한 설명이며 법적 무위험 보증은 아니다.

## 디자인 하네스 조사 (2026-11-14)

- 공개 설명에서 역할별 디자인 검토와 산출물 검증의 관점을 확인했다: [Open Design Agent](https://github.com/dragonoasis/open-design-agent/tree/e2c458d02feef0bc7d1c6819570af1b34de90698)(MIT 표시), [design-engineering](https://github.com/AgentsORG/design-engineering/tree/a79af5c5161dfa36a5cf2ab6423528936bc76df3)(MIT 표시), [taste-skill](https://github.com/Leonxlnx/taste-skill/tree/f6b76575f949707b4e3c37cd86cb44b0b98643e8)(MIT 표시), [better-web-ui](https://github.com/aladicf/better-web-ui/tree/af21dcfa71d83104a9e0beb04ffedf79f800f53c)(별도 제한 라이선스 표시). 저장소 수준 표시는 개별 자산·의존성의 권리를 확정하지 않는다.
- 외부 코드·설치 스크립트·문장·이미지·템플릿이나 폰트를 복사하지 않고, 이 저장소의 검토 요구에 맞춰 파일 정합성 도구와 지침을 자체 작성했다. `better-web-ui`는 재판매 및 소스 공개 관련 별도 조건이 있어 MIT로 취급하지 않았다. 어떤 도구도 설치하지 않았다.
- 신규 구현이라는 사실만으로 실질적 유사성이나 기존 권리 관계에 대한 법적 적합성을 보증하지 않는다. 독립 법률 검토는 수행하지 않았다.

## 시각 디자인 스킬 강화 (2026-11-14)

기존 프로젝트의 디자인 계획과 사용자 요구를 바탕으로 구성 선택·이미지 브리프·매체별 검토 지침 및 가상 사례를 작성했다. 외부 코드·템플릿·이미지·글꼴·문장을 복사하거나 의존성을 추가하지 않았다. `visual-design`의 기존 MIT 선언은 유지하며, 신규 파일의 실질적 유사성이나 과거 자료의 권리 문제를 법적으로 확정한 것은 아니다.

## 사용자 지정 11개 저장소 검토 (2026-11-14)

- 고정 HEAD와 저장소별 공개 안내·루트 라이선스·주요 고지의 확인 범위는 `archive/REPOSITORY-REVIEW-2026-11-14.md`에 기록했다. 코드·문장·이미지·모델·테스트·설치 스크립트나 의존성을 복사·설치하지 않았으며 이 프로젝트의 스킬 절차와 평가 사례를 새로 작성했다.
- Open WebUI는 별도 브랜딩 조건이 있고, Trafilatura는 이전 버전의 라이선스가 다르며, Kiwi·DeepSeek Harness·TalkAbout·OpenSearch에는 별도 고지나 데이터·의존성 확인 범위가 있다. 저장소 수준 표시를 개별 구성요소의 권리나 배포 적합성의 증거로 취급하지 않는다.
- 이 기록과 자체 작성은 개별 표현의 실질적 유사성, 기존 공개 이력의 권리 또는 법적 적합성을 보증하지 않는다. 독립 법률 검토와 과거 미확인 원본의 권리 검토는 수행하지 않았다.

## 평가 비교 방식 조사 (2026-11-14)

- 공개 저장소 [skill-eval-harness](https://github.com/adewale/skill-eval-harness)(저장소 표시 MIT), [harness-eval](https://github.com/redhat-community-ai-tools/harness-eval)(저장소 표시 Apache-2.0), [skillguard](https://github.com/OSSAfrica/skillguard)(저장소 표시 MIT)의 공개 설명을 읽어 평가 조건, 설정 검토, 보안 검사의 적용 범위를 비교했다. 저장소 수준 표시는 개별 파일이나 제3자 자산의 권리 확인이 아니다.
- 외부 코드·문장·테스트·데이터·의존성을 복사하거나 설치하지 않았다. 기존 비교기의 입력 계약을 이 프로젝트 요구에 맞게 변경했다. 해당 저장소의 라이선스를 이 프로젝트 전체에 적용하거나 기존 권리관계가 해결됐다고 판단하지 않는다. 유사성 대조와 독립 법률 검토는 수행하지 않았다.

기준일 2026-11-01. 당시 이 저장소의 기본 라이선스는 Apache-2.0이었다. 통합 검토 대상 저장소의 라이선스 상태와 반영 방식을 기록한다. 현재 적용 범위는 아래 MIT 전환 기록을 확인한다.

## MIT 전환 범위 (2026-11-11, 작업 트리)

- 사용자 요청에 따라 이번 작업에서 새로 작성한 독립 `document-authoring`, `visual-design` 스킬의 배포 라이선스를 MIT로 지정하고 각 디렉터리에 MIT 본문을 넣었다. 그 외 저장소와 플러그인 기본 라이선스는 Apache-2.0으로 유지한다. 스킬 ZIP과 복사 설치본은 해당 스킬의 LICENSE를 우선하며, 명시한 라이선스 파일이 없거나 MIT 저작권 표시·표준 본문이 검사 조건에 맞지 않으면 중단한다. 검사는 UTF-8 표준 MIT 본문을 공백 정규화해 비교하며 한 줄의 연도·권리자 표기를 요구한다. 다른 유효한 표기 방식은 자동 지원하지 않으며 수동 검토가 필요하다. 이 검사는 권리 보유 여부를 보장하지 않는다.
- 스킬별 MIT 표시는 이번 전환 범위를 명시하는 것이다. 원본의 요구사항·방법론을 참고했고, 고정 길이 문자열 대조는 번역·구조적 유사성·권리관계를 증명하지 않는다. 외부 원문의 보호되는 표현 또는 제3자 권리의 포함 여부가 확인되면 그 권리와 조건을 별도 검토한다.
- 나머지 스킬·코드 전체를 MIT 전용으로 전환할 만큼 선행 권리가 확인되지는 않았다. 특히 과거 RHEL 자료는 원본 미러를 확보하지 못했고 사용자는 기존 자료 소유를 알렸으나 그 이전 권리관계는 확인할 수 없다고 밝혔다. 기존 Apache-2.0의 고지 및 공개 과거 이력은 소급 변경하지 않는다.
- 실제 원본의 저작물·기여자·양도·이용허락을 확인하고 필요한 재구현과 검토를 마친 뒤 파일별 범위를 확정해야 한다. 단일 MIT 표시는 그 전에 하지 않는다. 이 기록은 법률 의견이나 권리 보증이 아니다.

## 사용자 제공 성장 가이드 반영 (2026-11-11, 작업 트리)

- 사용자가 제공한 작업 목표·검증 원칙을 기존 스킬과 평가기 요구에 맞게 작성했다. 외부 저장소의 코드·프롬프트·문장·글꼴·이미지·서식 파일을 복사하거나 의존성으로 설치하지 않았다.
- 후보 33개의 GitHub 저장소 수준 메타데이터를 확인했다. 자동 라이선스 감지는 개별 파일의 라이선스나 권리 확인이 아니며 실제 도입 전 고정 커밋, 제3자 고지와 조건을 별도 점검해야 한다. 범위는 `docs/archive/GROWTH-WORKFLOW-2026-11-11.md`에 있다.
- `document-authoring`과 `visual-design`에 새로 추가한 참고 문서는 각 스킬의 MIT 선언 범위에 속한다. 선행 자료의 실질 유사성이나 권리를 완전히 판별한 결과는 아니며, 이 선언은 과거 공개 이력의 미확인 문제를 해결하지 않는다.

## 원칙

1. **원문을 복사하지 않는다.** 통합한 문구는 이 저장소에서 새로 작성하고, 참고한 개념과 구성만 반영한다.
2. **라이선스가 확인되지 않은 자료는 옮기지 않는다.** 라이선스 파일이 없는 공개 저장소는 기본적으로 저작권자 권리가 유보된 상태로 본다. 같은 작성자의 저장소라도 이 저장소의 Apache-2.0이 자동으로 적용되지는 않는다.
3. **권리 범위가 섞인 자료는 제외한다.** 제3자 원문·인용·과거 기록이 섞였거나 재배포 허락이 확인되지 않은 경로는 통합하지 않는다.
4. **특정 대상이 보이는 자료는 제외한다.** 실명, 고객사, 조직, 내부 시스템, 실제 게시물 인용문이 포함된 자산은 저장소에 넣지 않는다.
5. **예시는 가상 값만 쓴다.** 실제 CVE·RHSA·계정·호스트·주소를 쓰지 않는다.

## 대상 저장소 판정

| 저장소 | 라이선스 상태 | 확인한 내용 | 반영 결과 |
|---|---|---|---|
| writing-style-doc | 라이선스 파일 없음 | 문체 원칙과 플랫폼별 보정 구성. 원문 미복사 | 문체 원칙·플랫폼 보정을 재작성해 흡수. 평가 방법은 `docs/EVALUATION.md`로 일반화 |
| blog-style | 라이선스 파일 없음 | 공개 전 점검과 작성 흐름. 원문 미복사 | 개인정보 점검·작업 흐름을 새로 작성 |
| redhat-cve-analysis | 라이선스 파일 없음 | 이 저장소의 rhel-cve가 이미 더 최신 형식 | 기존 스킬 유지. ZIP 패키징 방식만 참고 |
| claude-skills | 라이선스 파일 없음. 실명·조직·실제 게시물 인용 포함 | 글 유형·변주·작성 규칙 중 일반화 가능한 부분 | 글 유형·섹션 변주만 일반화해 흡수. 실명·조직·게시물 인용은 제외 |
| ChatGPT | MIT(자체 저작분) | 코드 리뷰·프롬프트·리서치·오피스·평가 지침 | 일반 지침을 재작성해 흡수. 벤더 모델·가격·라우팅, 호스트 전용 설정, 도메인 팩은 제외 |
| Claude | MIT(자체 저작분 한정). 일부 제3자 자료는 권리 미확정 | 리뷰 계약·회의록·임원 요약·평가 루브릭 | 일반 지침을 재작성해 흡수. 권리 미확정 경로·개인 이력·생성 배포본은 제외 |

## 라이선스 판단 근거

- 과거의 “아이디어·구성 참고라서 복제나 고지 문제가 없다”는 판단은 재사용 허가를 확정하지 않는다. 원문 라이선스가 없거나 권리 범위가 불분명하면 작성자가 같아도 문장·코드·구조·예시를 가져오지 않는다.
- 과거에 라이선스 미확인 자료를 전혀 옮기지 않았다는 포괄 주장은 2026-11-08 RHEL 미러 감사에서 반증됐다. `redhat-cve-analysis` 유래 RHEL 자료가 저장소 최초 커밋에 들어 있었고, 이후 재작성했지만 독립된 클린룸 작성 여부와 선행 권리는 확인되지 않았다. 이전 커밋·태그에는 옛 블롭이 남아 있다. 상세 근거와 한계는 아래 RHEL 계보 감사와 D-020 정정 주석을 따른다.
- Claude 저장소의 제3자·권리 미확정 경로는 권리 허가가 확인될 때까지 사용할 수 없는 자료로 취급한다. 조회했다는 사실이나 작성자 동일성은 사용·재배포 권한이 아니다.
- 출처 대장은 소재와 검토 근거를 남길 뿐, 라이선스나 독창성에 대한 법률 보증이 아니다.

## 제3자 고지

2026-11-01 당시 통합에서 작성자는 외부 원문의 문장·코드·템플릿을 복제하지 않았다고 기록했다. 이는 해당 당시의 기록이며 이후 콘텐츠 전체의 유래나 제3자 권리를 법적으로 확정하지 않는다. 실제 원문이나 파생물을 배포하는 경우 해당 라이선스와 권리자 고지·변경 표시를 별도로 확인한다.

### 개별 배포물 재점검 (2026-11-11)

- 기존 개별 스킬 ZIP은 저장소 루트의 Apache-2.0 본문을 포함하지 않았다. 독립 배포물에서 수신자가 라이선스 조건을 확인할 수 없는 문제를 보완해 ZIP과 복사 방식 설치본에 스킬 자체 LICENSE가 있으면 이를, 없으면 저장소 LICENSE를 포함한다. 플러그인 배포 폴더에도 루트 LICENSE와 동일한 본문을 추가한다. 심볼릭 링크 방식은 원본 폴더를 참조하므로 별도 복사본이 아니다.
- 라이선스 본문 포함은 원본 유래·권리자 고지·변경 표시나 제3자 자산의 이용 권한 확인을 대체하지 않는다. 해당 조건의 적용 여부와 개별 배포 경로의 권리는 별도 판단한다. 이전에 배포된 ZIP이나 공개 이력은 이 수정으로 바뀌지 않는다.
- AI-Harness 고정 커밋의 트리에서 루트 Apache-2.0과 하위 `design-evidence-harness` MIT 라이선스를 확인했고 별도의 NOTICE 파일은 찾지 못했다. 해당 트리 밖의 자료나 제3자 권리까지 확인한 것은 아니다.
- 2026-11-11 GitHub 메타데이터에서 참고 저장소는 비공개, 이 저장소는 공개 상태였다. 공개된 출처 문서에는 참고 저장소 이름과 경로·구조 정보가 기재되어 있다. 공개 권한이나 기밀유지 약정은 라이선스 표시만으로 확인할 수 없으므로 권리자가 별도 검토해야 한다.
- 기존 RHEL 원본의 과거 블롭과 유래는 아래 계보 감사에 기록된 미해결 위험이다. 이 문서는 침해 여부나 이용 허락을 법적으로 판정하지 않는다.
- 조건 원문: [Apache-2.0 제4조](https://www.apache.org/licenses/LICENSE-2.0), [MIT 허가문](https://opensource.org/license/mit). 적용 범위는 실제 포함·수정된 저작물과 권리관계에 따라 판단한다. 한국에서의 저작물·2차적저작물 판단에는 [저작권법](https://www.law.go.kr/lsInfoP.do?lsiSeq=285693) 등 적용 법률을 확인해야 한다.
- 이후 배포 검증 보강: MIT 선언 시 표준 본문과 저작권 표시를 검사하고, 패키지·복사 설치 시 검증에 사용한 `SKILL.md`와 라이선스 바이트를 사용한다. 라이선스 선언은 단일 식별자와 단순 인용·주석 형식만 지원하며 중복·빈 값·복합 표현은 거부한다. 라이선스 경로가 디렉터리처럼 파일이 아니면 기존 설치본 교체 전에 중단한다. 스킬 선택은 직접 하위 폴더의 이름으로 제한하고, 스킬 원본의 심볼릭 링크·트리 밖으로 해석되는 경로를 거부한다. 설치 대상에 스킬 폴더를 링크하는 `--link` 기능은 별개다. 다른 유효한 선언도 자동 지원하지 않을 수 있으므로 수동 검토가 필요하다. 그 외 파일 전체를 동시점 스냅샷으로 고정하거나 다른 선언의 법적 유효성·권리 관계를 판정하지 않으며, 동시 변경에 대한 OS 보안 경계가 아니다. 과거 ZIP과 공개 이력은 바뀌지 않는다.

### 재검토와 배포 로직 보강 (2026-11-11)

- 당시 Apache-2.0 유지: 프로젝트 라이선스를 바꾸는 것만으로 타인의 권리를 새로 취득하거나 기존 배포·공개 이력을 소급 정정할 수 없다. 이후 사용자 요청에 따른 신규 스킬의 부분 MIT 전환은 문서 상단에 별도로 기록한다.
- 기존 이력과 현재 RHEL 파일을 재비교했다. 과거 `ab5fcf2`와 현행 검사기·보고서 형식 파일에 연속 일치가 있으나 이는 같은 프로젝트의 이전 버전과 비교한 결과다. 권리 미확인 원본과의 동일성을 뜻하지 않는다. 기록된 과거 미러는 이 환경의 확인된 경로에서 찾지 못해 원본 대조·권리관계를 이번에 재검증하지 못했다.
- 이전 정정 이력과 미확인 범위는 보존한다. 권리자·기여자 및 실제 이용허락, 현재 파일의 파생 여부, 공개된 과거 블롭과 이미 배포된 사본의 처리 범위는 확인되지 않았다. 독립 법률 검토와 원본 확보가 필요하다.
- 사용자 진술(2026-11-11): 기존 자료는 사용자가 소유하지만 그 이전의 권리관계는 확인할 수 없다. 이 진술은 선행 제3자 자료의 권리와 재배포 허락을 확인한 것으로 취급하지 않는다.
- Git 작성자 통계에는 사용자 계정의 서로 다른 표기와 자동화 도구 명의가 나타난다. 커밋 작성자 표기는 저작권자, 고용관계, 선행 자료 권리 또는 재라이선스 동의를 증명하지 않는다.
- 배포 안전장치: 저장소 검증기가 루트 라이선스와 플러그인 배포본의 사본을 비교한다. 복사 설치는 스킬별 라이선스가 없으면 루트 본문을 사용하고, 필요한 본문이 없거나 비어 있으면 기존 설치본을 교체하기 전에 중단한다. 독립 스킬 ZIP에도 비어 있지 않은 본문을 넣는다. 이 검사는 라이선스 내용의 권리 귀속이나 제3자 저작물의 허가를 판정하지 않는다.

### RHEL 보고서 검사기 재설계 (2026-11-11, 작업 트리)

- 과거 이력과의 비교에서 긴 구현 구간이 남아 있던 `rhel-cve/scripts/check_report.py`를 입력 정규화·단건/통합 규칙·표 검증을 나누는 구조로 다시 작성했다. 단건 보고서는 제목의 CVE와 파일명도 대조한다.
- 이 저장소의 과거 커밋 `ab5fcf2`와 현행 파일을 줄 단위로 비교할 때 연속 5줄 이상이고 공백을 제외한 길이가 120자 이상인 일치 블록은 0건이었다. 비교 대상은 이 저장소의 과거 버전이며 권리 미확인 원본 미러가 아니다.
- 기존 구현과 테스트를 읽은 상태에서 수행한 재설계이므로 독립된 작성자가 수행한 블라인드 클린룸이라고 부르지 않는다. 원본과의 실질적 유사성·선행 권리, 검사기 이외 RHEL 자료의 권리와 이미 공개된 이력은 미확인으로 남는다. 이번 변경만으로 법적 적합성이나 전체 MIT 전환을 보증하지 않는다.

## 민감정보 배제 확인

- 특정 기관·고객·개인 이름, 내부 시스템 경로·주소, 실제 게시물 인용문, 실제 CVE/RHSA 번호, 실제 계정·호스트 정보를 저장소에 넣지 않았다.
- 예시 값은 모두 가상이다. `scripts/validate_repo.py`가 실제 형식의 CVE/RHSA, 이메일, IP, 사용자 홈 경로, 토큰 패턴을 검사한다.
- 검사는 기계적 패턴 확인이며, 문장 단위의 특정 대상 포함 여부는 사람이 최종 검토한다.

## 원문 대조 검사

통합 문구가 원본 저장소 문장을 그대로 옮기지 않았는지 2026-11-01에 기계 대조했다.

- 방법: 여섯 저장소의 모든 텍스트 파일을 공백 기준으로 정규화한 뒤, 이 저장소의 신규·수정 문서에서 40자 이상 연속 일치 구간을 찾았다.
- 결과: 본문 산문 일치 0건. 남은 2건은 이 저장소가 인용한 공식 문서 URL이며 저작물 복제가 아니다.
- 코드·설정 파일의 짧은 일치는 `#!/usr/bin/env python3`, `from pathlib import Path`, JSON 스키마 URL·필드명, Markdown 표 구분선처럼 표준 상용구와 API 이름이다. 창작 표현이 아니므로 복제로 보지 않는다.
- 대조 중 20~49자 겹침 9건(문체 보정 문구와 기존 문체 규칙 일부)을 찾아 전부 새 표현으로 다시 썼다. 재검사에서 40자 이상 일치가 사라졌다.
- 한계: 연속 문자열 일치만 본다. 의미·구조의 유사성이나 번역을 통한 모방은 판정하지 않는다.

## 파일별 출처 대장

| 파일 | 원본에서 참고할 것 | 다른 로직으로 구현하는 방법 | 비상 원복 |
|---|---|---|---|
| `plugins/myway/skills/incident-rca/` | RCA가 갖춰야 할 항목(사실·가설·타임라인·조치)과 목적 | 서술형 보고서 대신 증거 ID를 붙인 판정표 중심으로 재구성한다. 사실마다 E1, E2를 부여하고 가설표가 그 ID를 참조하게 한다 | 디렉터리 삭제 |
| `plugins/myway/skills/writing/references/blog-post.md` | 공개 전에 확인해야 할 개인정보·사실 항목 | 항목을 나열하는 대신 게시 전 확인을 4단계 판정 절차(수집 → 분류 → 제거 → 재확인)로 바꾼다 | 파일 삭제 + SKILL.md 링크 제거 |
| `plugins/myway/skills/writing/references/platform-notes.md` | 플랫폼별로 어긋나는 지점의 목록 | 산문 목록 대신 환경×위험요인×확인 방법 표로 재구성한다(현재 구현) | 파일 삭제 + SKILL.md 섹션 제거 |
| `scripts/package_skill.py` | 업로드 ZIP 요구(스킬 폴더가 ZIP 최상위, SKILL.md 포함) | `zipfile` 직접 쓰기 대신 임시 폴더에 복사한 뒤 표준 압축 API로 묶고, 필요하면 파일 시각을 고정한다 | 파일 삭제 + 테스트·README 참조 제거 |
| `plugins/myway/plugin.json` | 플랫폼이 읽는 필드 목록 | UI 메타데이터를 이 파일에서 빼고 `agents/openai.yaml`로 옮겨 최소 필드만 남긴다 | 파일 삭제 + 검증기 검사 제거 |
| `docs/LICENSES.md`, `docs/PLATFORMS.md` | (자체 문서, 참고 원본 없음) | 문제 시 DECISIONS에 요약을 흡수하고 문서를 합친다 | 파일 삭제 |
| 수정 파일 15개(매니페스트·README·CLAUDE.md·docs·scripts·tests) + 신규 `tests/test_integration.py` | 각 플랫폼 공식 문서와 기존 저장소 계약 | 계약을 다시 읽고 필드를 재구성한다 | `git restore` + 신규 테스트 파일 삭제 |
| `plugins/myway/skills/code-review/`, `prompt-engineering/`, `research-brief/` | 리뷰 계약·프롬프트 규칙·조사 규칙 | 각 스킬의 구조를 새로 설계한다(심각도 표, 평가 케이스, 출처 등급 표) | 디렉터리 삭제 |
| `writing/references/blog-types.md`, `executive-summary.md`, `meeting-notes.md` | 글 유형 분류·요약 구조·회의록 구조 | 유형 표·1페이지 구조·결정/할 일 표로 재구성 | 파일 삭제 + SKILL.md 링크 제거 |
| `office-docs/references/office-work.md` | 오피스 작업 규칙 항목 | 점검표로 재구성 | 파일 삭제 + SKILL.md 링크 제거 |
| `docs/REVIEW-CONTRACT.md`, `docs/EVALUATION.md` | 리뷰 심각도·평가 루브릭 | 저장소 문서 형식으로 재작성 | 파일 삭제 |

## 소스 저장소 제거 대비 흡수

소스 저장소를 정리할 예정이라, 남아 있던 일반 지침을 이 저장소 안으로 흡수했다. 원문 문장을 복사하지 않고 재작성했으며, 특정 대상·권리 미확정 자산은 흡수 대상에서 제외했다.

| 흡수한 자산 | 위치 |
|---|---|
| 리뷰 심각도·증거 요건·검증 공백 | `plugins/myway/skills/code-review/`, `docs/REVIEW-CONTRACT.md` |
| 프롬프트 구조·경계·평가 케이스 | `plugins/myway/skills/prompt-engineering/` |
| 조사 출처 등급·상충 처리·브리프 형식 | `plugins/myway/skills/research-brief/` |
| 글 유형·제목·섹션 변주 | `plugins/myway/skills/writing/references/blog-types.md` |
| 1페이지 임원 요약 | `plugins/myway/skills/writing/references/executive-summary.md` |
| 회의록·결정·할 일 | `plugins/myway/skills/writing/references/meeting-notes.md` |
| 오피스 작업 규칙(원본 보존·검산·접근성) | `plugins/myway/skills/office-docs/references/office-work.md` |
| 평가 루브릭·paired trial | `docs/EVALUATION.md` |
| 플랫폼별 설치·보정·갱신 | `docs/PLATFORMS.md`, `README.md` |
| ZIP 패키징 | `scripts/package_skill.py` |

### 흡수하지 않은 것

- 조직·고객·개인 실명, 실제 게시물 인용문, 내부 시스템·목적지
- 벤더 모델 코드명·가격·라우팅·프리셋(변동이 빠르고 검증 불가)
- 호스트 전용 설정(메모리·알림·세션 기록), 생성 배포본, 대형 프레임워크 런타임(훅·서브에이전트)
- 권리 미확정 경로(외부 가이드 기반 자료·과거 기록)와 제3자 원문
- 실제 CVE/RHSA·계정·호스트·주소

흡수 후 원문 대조(40자 창)를 다시 실행했고, **이번에 새로 작성한 파일**에서는 본문 일치가 0건이었다(공식 문서 URL 제외).

## AI-Harness (Apache-2.0) 검토

- 라이선스: Apache-2.0. 이 저장소와 호환된다. 클론 98파일을 읽고 검토했다.
- 흡수(재작성): `evidence-first` 스킬, `report-editing`·`deck-evidence`·`handoff` 레퍼런스, `scripts/blind_review.py`(개념 이식), `docs/REVIEW-CONTRACT.md`·`docs/EVALUATION.md` 보강.
- 제외: phase-gate 워크플로, 훅·서브에이전트, ToolBroker, attestation, 지식 그래프, 성숙도·배포 문서. 이 저장소는 스킬 배포용이고 런타임 하네스가 아니다(D-005·D-014 유지).
- 제3자: `design-evidence-harness` 스킬은 alchaincyf(花叔·花生) MIT, evidence-preserving 원칙은 blader/humanizer MIT를 참고한다. 이번 흡수는 개념 재작성이며 원문·코드 복사가 없다. 향후 코드를 직접 복사하면 Apache-2.0 고지와 MIT 고지를 함께 남긴다.

### 2026-11-11 현행 스냅샷 재검토

- 원본 커밋 `f8ad6d70c035d8cd8606b1aae66767b169baebac`의 파일 213개를 확보해 분류했다. 루트 Apache-2.0 외 하위 MIT 고지와 제3자 출처를 별도로 확인했다.
- 쌍별 집계·사용량 출처 구분·문서별 부분 실패 판정의 요구사항만 참고해 현재 프로젝트에 맞게 새로 작성했다. 원본 파일이나 제3자 에셋을 복제하지 않았다.
- 새 집계 코드와 테스트 및 관련 추가 코드·지침에 대해 원본 213개 파일과 40자 창 비교를 수행했다. 공백을 제외한 길이 20자 미만의 창을 제외하면 신규 스크립트와 테스트는 일치 0건이며, 기존 파일 추가분에서는 일반적인 Python 테스트 구문에 걸친 창 3건이 일치한다. 비교 범위와 한계는 `docs/archive/AI-HARNESS-REVIEW-2026-11-11.md`에 기록한다.

## 기존 유래 콘텐츠 (이번 작업 이전)

이번 작업 전에 이미 통합돼 있던 일부 문장은 같은 작성자의 이전 저장소에서 유래했다. 예: `rhel-cve`의 판정 규칙과 참조 문서, `writing`·`office-docs`의 일부 규칙.

- 출처 대장에 이름이 적힌 같은 작성자의 과거 저장소라도 별도 권리 허가가 확인되지 않으면 재사용 허락으로 간주하지 않는다. 라이선스가 없거나 권리 범위가 불명확한 자산은 새로 옮기거나 재배포하지 않는다.
- 과거의 문자열 대조 통과 기록은 문자 일치만 검사했으며, 의미·구조 유사성이나 이용 허락을 증명하지 않는다. 보존된 로컬 원본과의 대조 결과, 별도 명시적 허가 없이는 이전 유래 콘텐츠의 배포 권한을 본 문서가 확인한 것으로 해석하지 않는다.
- 이후 위험이 확인되면 원본 문구·코드를 유지한 채 일부만 손보지 않는다. 기능 요구만 따로 정리하고, 다른 구성·흐름으로 다시 만든 뒤 해당 파일의 유래를 새로 검사한다.

## 라이선스 문제 발생 시 대응 — 원본 참고 재구현 우선

트리거: 외부 권리 주장 접수, 배포 심사 거절, 원문과 실질 유사 발견, 라이선스 표기 누락 발견.

원칙: **원복이 아니라 원본을 참고한 다른 로직 구현이 먼저다.** 원본은 "무엇을 해야 하는가"(요구사항·동작·제약)를 확인하는 데만 쓰고, 표현·문장·코드·구조는 새로 만든다. 원복은 재구현이 불가능하거나 시간이 필요할 때의 임시 조치다.

### 1단계 — 원본에서 요구사항만 확인

1. 문제가 된 원본의 README·동작·입출력·공식 문서를 읽고 "이 기능이 만족해야 하는 조건"을 목록으로 적는다.
2. 원본의 문장·코드·주석·화면 구성은 이 단계에서 옮겨 적지 않는다. 조건만 요약한다.
3. 요구사항 목록을 `docs/DECISIONS.md`의 재구현 항목에 붙인다.

### 2단계 — 다른 로직 설계

1. 같은 목적을 다른 구조·알고리즘·데이터 흐름·문장 형식으로 표현한다(예: 서술형 → 표, 단일 파일 → 단계 분리, 반복 계산 → 사전 계산).
2. 위 대장의 "다른 로직으로 구현하는 방법"을 출발점으로 삼아 이 저장소의 구조에 맞게 바꾼다.
3. 원본과 같은 인터페이스가 필요하면 이름만 유지하고 내부 구현은 새로 설계한다.

### 3단계 — 구현과 검증

1. 구현 후 `python scripts/validate_repo.py`와 `python scripts/run_tests.py`를 통과시킨다.
2. 원본 텍스트와 40자 이상 연속 일치가 없는지 대조한다. 일치가 나오면 그 구간만 다시 쓴다.
3. 플랫폼 검증(`claude plugin validate`, `codex plugin marketplace`, `grok plugin validate`)을 다시 실행한다.
4. 버전을 minor 이상 올리고 `docs/VERIFICATION.md`에 확인 상태를 적는다.

### 4단계 — 비상 원복 (최후 수단)

- 임시 비활성화: 위 대장의 "비상 원복" 열대로 해당 자산만 떼어내고 검증을 다시 통과시킨다.
- 전체 철회: 커밋 전에는 `git restore --source=HEAD --staged --worktree .`와 신규 파일 목록 삭제, 커밋 후에는 `git revert <통합 커밋>`을 쓴다. `git clean -fd`처럼 범위가 넓은 명령은 쓰지 않는다.
- 삭제와 push는 사용자 승인 후에 한다.

### 재구현 기록 템플릿

- 문제 자산:
- 원본에서 확인한 요구사항:
- 다른 로직(구조·알고리즘·문장):
- 복제하지 않은 것:
- 검증: validate / tests / 40자 대조 / 플랫폼 CLI
- 버전:

## 2026-11-08 RHEL 계보 감사

- 사용자의 라이선스 지침에 따라 미커밋 작업 전 로컬 미러 `_archive/repos-deleted-2026-11-02/redhat-cve-analysis.git`의 `0e7222d`를 오프라인 비교했다. 해당 HEAD에는 LICENSE/COPYING 파일이 없으므로 재배포 권한 근거로 삼지 않는다.
- 미러와 이번 작업 전 RHEL 자료 수집·판정·요약 문서, `epss_kev.py` 사이에 긴 동일 행 블록이 다수 확인됐다. 예: 이전 `batch-summary.md` 원문 131줄 중 127줄, `data-sourcing.md` 146줄 중 137줄, `epss_kev.py` 143줄 중 137줄이 5줄 이상 동일 블록에 포함됐다. 이 수치는 법적 표절 판정이 아니라 위험 근거다. 엄격한 사용 원칙에 따라 해당 내용은 기능 요구사항만 남겨 다른 구성으로 다시 만들었다.
- 같은 고정된 광범위 취약 문구가 `report-example.md`, `report-format.md`, `check_report.py`에 들어 있었고 모두 별도 범위 제한 설명과 열·행 구조 검사로 바꿨다.
- `report-example.md`와 `report-format.md`는 원본의 동일 행 블록이 없었다. 다만 기능 서식은 비슷할 수 있어 행 검사만으로 독립 발명을 증명하지 않는다. `check_report.py`는 원본의 6장 검사기와 다른 5장 Confluence 형식을 대상으로 하며 predecessor에서 통합 검사를 확장했다. generic CLI tail 6줄은 공통으로 남는다.

### 파일별 추적 (1.22.0 작업 트리)

원본·기여자·허락 범위, 공개된 과거 파일과 배포 이력을 파일 단위로 남긴다. 각 행의 허락 상태는 확인 시 갱신하고, 확인 전에는 미확인으로 둔다. 이 표는 해당 파일의 권리 귀속이나 이용 허락을 확정하지 않는다.

| 파일 | 유래 | 원본 확보 | 현행 상태 | 허락 상태 |
|---|---|---|---|---|
| RHEL 자료 수집·판정·요약 문서(과거 `batch-summary.md`·`data-sourcing.md` 등) | 과거 redhat-cve-analysis 유래 | 로컬 미러 `_archive/repos-deleted-2026-11-02/redhat-cve-analysis.git`의 `0e7222d` | 기능 요구사항만 남기고 다른 구성으로 재작성 | 미확인(원본 확보·권리자·기여자·허락 범위) |
| `epss_kev.py` | 과거 구현 유래 | 같은 미러 `0e7222d` | 기능 요구사항만 남기고 재구현 | 미확인 |
| RHEL 보고서 형식·검사기(현행 `check_report.py`·스킬) | 과거 이력 유래 | 과거 커밋 `ab5fcf2`(이 저장소) | 5장 Confluence 형식으로 재설계 | 미확인(과거 블롭은 이력에 공개됨) |
| `check_report.py` 이후 확장분 | 이 저장소 | 이 저장소 이력 | 통합 검사 확장 | 미확인(선행 권리) |
| 그 외 RHEL 스킬 지침·사례 | 기존 프로젝트 요구와 자체 가상 평가 | 확인된 경로에 원본 미러 없음 | 자체 작성 | 미확인(권리자 확인·전문가 검토 필요) |
- 재작성 대상(`SKILL.md`, 요약/자료 수집/판정 문서, 예제·서식, EPSS/KEV 도구)의 5줄 이상 연속 일치 블록은 미러와 0건이다. 고정 주의문은 제품별 근거 범위 안내로 새로 썼고 checker는 고정 문구가 아니라 표 구조를 검사한다.
- EPSS/KEV 실행기는 별도 요청 정규화, 묶음 조회, ID별 CSV 폴백, 카탈로그의 스키마·개수·중복 검증 흐름을 사용한다. EPSS 필드 누락과 KEV 카탈로그 실패를 서로 다른 상태로 유지한다.
- 문자열 대조는 번역·의미/구조 유사성·법률 결론을 보증하지 않는다. 수정은 버전 1.14.4의 forward correction이며 validator PASS, 전체 124개 테스트·실패 0·skip 0으로 확인했다. 원격 이력을 다시 쓰지 않는 방식이므로 `ab5fcf2`와 이미 받은 clone에는 이전 자료가 남는다. 후속 수정은 `e3210e8`로 main에 커밋했다. 외부 법률 검토나 다른 자료원의 권리 조사는 하지 않았다.

## 원본 저장소 보존 상태 (2026-11-02)

- 통합 대상이던 여섯 저장소는 2026-11-02에 GitHub에서 삭제됐다.
- 삭제 전 전체 이력을 `git clone --mirror`로 백업했다(작업공간 밖 `_archive/repos-deleted-2026-11-02`).
  - writing-style-doc: HEAD 5b81292, 13 refs
  - blog-style: HEAD f1573c5, 1 ref
  - redhat-cve-analysis: HEAD 0e7222d, 2 refs
  - claude-skills: HEAD d21541d, 1 ref
  - ChatGPT: HEAD 7b40bd5, 24 refs
  - Claude: HEAD dbf196a, 43 refs
- 로컬 최신 상태는 `archive/upstream-main`, `archive/origin-main` 브랜치로 보존했다.
- 분석용 클론(`_integration-src`, `_integration-src2`)은 2026-11-02에 제거했다.
- 이 저장소는 여섯 저장소에 실행·설치 의존이 없다(참조 0건 확인). 문서의 저장소 이름은 출처 기록으로만 남는다.
- 삭제 후 원문 대조·출처 재감사는 백업 미러로만 가능하다.

## 방법론 참고 출처 (2026-11-02)

이번 보강은 아래 MIT 저장소의 개념·절차를 참고해 한국어로 새로 작성했다. 원문 문장·코드는 복사하지 않았다.

- obra/superpowers (MIT): 완료 전 검증 게이트, 체계적 디버깅, 리뷰 요청·수용 절차
- addyosmani/agent-skills (MIT): 5축 리뷰, 품질 기준 약화 탐지, 보안 위협 모델, ADR
- DietrichGebert/ponytail (MIT): 최소 변경·범위 확인
- JuliusBrussee/caveman (Apache-2.0), GoogleChrome/modern-web-guidance-src (Apache-2.0): 2026-11-24에 평가 절차 개념(간결 지시 대조군, 저장 응답 재적용)만 참고했다. 문장·코드는 복사하지 않았고 현재 스킬·스크립트에 반영된 것도 없다. `docs/REJECTED-SKILLS.md`에 판정을 남겼다.
- MengTo/Skills (MIT), elementalsouls/Claude-BugHunter (MIT), mvanhorn/last30days-skill (MIT), anthropics/skills의 skill-creator(해당 디렉터리의 `LICENSE.txt`는 Apache-2.0이며 저장소 루트에는 라이선스 파일이 없다): 2026-11-24에 목표어의 게이트화, 독창성 점검, 증거 가림 기준, 조회 결과 구분, 변별력 없는 검사 탐지 개념만 참고했다. 문장·코드는 복사하지 않고 새로 작성했다.

MIT 고지는 원문의 복제물에 붙이는 의무다. 이번 추가는 복제가 없어 고지문을 포함하지 않았고, 출처를 이 문서에 남긴다. 향후 원문을 직접 인용하면 MIT 저작권 표시와 허가 고지를 함께 넣는다.

- Anthropic 공식 저장소(anthropics/skills)의 document skills는 **설치·사용만 안내**했고 코드·문서를 복사하지 않았다.
  - 2026-12-16 정정: 이 줄은 '이용약관을 따른다'고만 적었으나, 같은 날 `gh api`로 확인한 현재 사실은 다르다. 저장소 루트에는 라이선스 파일이 없고, `skills/` 아래 19개 폴더 중 docx·pdf·pptx·xlsx·skill-creator를 포함한 18개에 Apache-2.0 `LICENSE.txt`가 있으며 `doc-coauthoring`에는 라이선스 파일이 없다(확인한 폴더 5개는 직접 본문 확인, 나머지 13개는 폴더 목록으로만 확인했으므로 일부는 NOT VERIFIED).
  - 따라서 '라이선스상 복사 불가'라는 1.7.0 시점의 판단은 현재 폴더 라이선스와 맞지 않는다. 그래도 이 저장소의 방침은 바뀌지 않는다. 복사하지 않고 설치·사용 안내만 하며, 필요한 로직은 새로 구현한다. 폴더 라이선스는 바뀔 수 있으므로 반영 전에 그 시점의 파일을 다시 확인한다.
- ProposalSkills(작성자 본인 저장소, 라이선스 없음)는 병행 사용 안내만 하고 내용을 복사하지 않았다.

## 시각 검증 참고 출처 (2026-11-04)

- [oil-oil/oil-ui](https://github.com/oil-oil/oil-ui/tree/0d64a00f3a5c45bf7a30d35bded9b7c0fdff2128)는 MIT 라이선스다. 화면 증거·독립 평가의 개념을 기존 스킬과 평가 문서에 맞게 한국어로 재작성했다.
- 원본 문장·코드·도구·이미지·폰트를 옮기지 않는다. 폰트와 외부 소재는 원본 저장소 라이선스와 별도 조건이 적용될 수 있다. 원본이나 상당 부분을 나중에 복제하면 MIT 저작권·허가 고지 등 해당 조건을 검토한다.
- 시각 품질에 대한 실제 모델 평가와 플랫폼별 실행은 별도로 확인해야 한다. 문자열 대조는 번역이나 의미적 유사성을 판정하지 못한다.

## 실험·협업 참고 출처 (2026-11-04)

- [karpathy/autoresearch](https://github.com/karpathy/autoresearch/tree/228791fb499afffb54b46200aca536f79142f117): README에 MIT가 표시되나 해당 커밋에 별도 LICENSE 파일이 없었다. 기준선·실험 기록 개념만 참고하며 코드와 프롬프트는 옮기지 않는다.
- [google-research/harness2](https://github.com/google-research/harness2/tree/6868817518876de8fd170c6a8354daca273b6191): 본체 Apache-2.0, 제3자 자산·벤치마크는 별도 조건이다. 비교·실패 분모·증거 경계의 개념만 참고하며 코드와 데이터는 옮기지 않는다.
- [deepseek-ai/dsh-superagent-prototype](https://github.com/deepseek-ai/dsh-superagent-prototype/tree/8c32a9dc5d72c033816c6a8110b37f40cf94fba4): MIT. 요청 범위·상태 구분의 개념만 참고하며 런타임과 프롬프트는 옮기지 않는다.
- 이 저장소의 문서·코드·사례는 위 개념을 현재 요구와 기존 구현에 맞춰 새로 설계한다. 제3자 자산의 사용 권리는 별도 검토 없이 이어받지 않는다. 직접 복제 시 해당 라이선스와 고지 조건을 다시 검토한다.

## AI 말투 패턴 판정 참고 출처 (2026-11-05)

- [blader/humanizer](https://github.com/blader/humanizer/tree/0ef9fe5) (MIT, © 2025 Siqi Chen): AI 글의 구조적 말투 패턴 분류와 "단독 발견은 수정 사유가 아님" 판정 원칙의 개념만 참고했다. `writing/references/editing-checklist.md`의 "AI 말투 단서 판정" 표는 한국어 편집 기준으로 새로 작성했다.
- 원문 SKILL.md 문장·예시·영어 단어 목록은 옮기지 않았다. 영어 고유 현상(하이픈 붙임, 영문 서수, be동사 대체)은 판정 기준에서 제외했다. 기존의 사실 보존·무발명 규칙과 겹치는 부분은 이미 있던 항목을 유지하고 중복을 새로 붙이지 않았다.
- 40자 연속 문자열 대조에서 새로 추가한 문단과 원본 간 일치 0건을 확인했다. 이 대조는 문자열 한정이며 번역·의미 유사성과 실제 모델의 편집 품질은 판정하지 않는다.

## 제안된 글쓰기·디자인·리뷰 자료 대조 (2026-11-19)

- [anti-slop](https://github.com/miqdadbadjuber/anti-slop/tree/1969b459f843603ba2efbbb24e8e1bf963c889b3)은 루트 MIT이며 영문 문장 및 UI 지침을 확인했다. 원문의 표현 목록과 예시는 반입하지 않았다.
- [jakubkrehel/skills](https://github.com/jakubkrehel/skills/tree/547d415dc10a23e66088eba5aa6664e6e772432c)는 루트 MIT이며 변경분 UI 리뷰와 통합 리뷰의 진입 문서를 확인했다. 같은 폴더의 상세 기준 전체는 검토하지 않았다.
- [pbakaus/impeccable](https://github.com/pbakaus/impeccable/tree/b49177d32788f2dc585c42831d845dacf1ebed2c)은 루트 Apache-2.0이다. 별도 [NOTICE](https://github.com/pbakaus/impeccable/blob/b49177d32788f2dc585c42831d845dacf1ebed2c/NOTICE.md)는 제3자 플랫폼 지침, 폰트와 MPL-2.0 자산을 명시한다. README 및 루트 라이선스와 NOTICE를 확인했다. 개별 참조·에셋 전체의 권리 확인은 하지 않았다.
- [mattpocock/skills](https://github.com/mattpocock/skills/tree/5863806dd4e15c63174bee4e7515a4256792ecfa)는 루트 MIT이며 코드 리뷰 진입 문서를 확인했다. [addyosmani/agent-skills](https://github.com/addyosmani/agent-skills/tree/8c99fa36d90068c82d547f7c12a9d67a3e95f4ee)의 루트 MIT와 과거 반영 기록을 확인했다.
- cstack은 소유자 URL이 명시되지 않았다. [goodnight000/cstack](https://github.com/goodnight000/cstack/tree/72c4a9be18c1a7d455ecc3f5a4d4547725970a10)의 루트 MIT와 현재 목록에는 제안된 코드 리뷰 스킬이 없다. 별도 [irg1008/cstack](https://github.com/irg1008/cstack/tree/b7e1933fa7485bb9bf937922862a7fc1fa43b738)은 루트 MIT이며 README에 다중 리뷰와 자동화를 명시한다. 후자는 제안 설명과 유사하지만 원래 보고서의 대상인지는 미확인이다. 두 저장소의 상세 참조 파일 전체는 읽지 않았다.
- [Remotion](https://github.com/remotion-dev/remotion/blob/3fcd5ae3eb8b30f40037983410217183ce3ddb81/LICENSE.md)은 이용자의 조직 유형·규모에 따른 자체 조건을 둔다. 영상 코드나 자산은 반입하지 않았다. [Anthropic skills](https://github.com/anthropics/skills/tree/e4bb5d960d87126ff3b3a8af1a104b7db67560ba)에서 canvas-design, web-artifacts-builder, frontend-design, docx의 각 LICENSE.txt와 선언을 확인했으며 네 파일은 Apache-2.0이다. 이 확인은 앞선 과거 조사 시점의 기록을 현재 전체 저장소 조건으로 확대하지 않는다. 글꼴·스크립트와 다른 스킬의 개별 조건은 미검토이며 이번 구현에 사용하지 않았다.

- 제안에 적힌 diagram-design과 motion-design-skill은 소유자가 없는 이름이며 동명 후보가 여러 개여서 특정 원본의 라이선스로 간주하지 않았다. markdown-viewer와 taste-skill의 상세 배포 조건 및 실행 경로는 이번에 전체 검토하지 않았다. 외부 패키지는 설치하지 않았다.

변경된 지침은 기존 스킬의 요구와 위 자료에서 관찰한 기능 공백을 바탕으로 새로 작성했다. 외부 문장·예시·실행 코드·폰트·이미지를 복제하지 않았다. 재작성과 출처 기록만으로 저작권 적합성이나 제3자 권리를 보증할 수는 없다. 나중에 자료를 직접 복제·변형할 경우 대상 파일별 조건과 고지, 배포 범위를 다시 확인한다.

## 제품 관리 제안 대조 (2026-11-19)

- [hah23255/pm-claude-skills](https://github.com/hah23255/pm-claude-skills/tree/0ee3c267163d096314b7d5c10520eb5b1a1f4ba7)은 루트 MIT, [product-on-purpose/pm-skills](https://github.com/product-on-purpose/pm-skills/tree/3456e5e309f38ac2a66943f20d4aaf8031268dfb)는 루트 Apache-2.0, [menkesu/awesome-pm-skills](https://github.com/menkesu/awesome-pm-skills/tree/c1b6e2da2f524237e1b24ae958b3b9da579e132d)는 루트 MIT와 별도 출처 고지가 있다. 대표 PRD·명세 진입 문서와 루트 라이선스를 확인했다.
- [coderblackcat/Product-Manager-Skills](https://github.com/coderblackcat/Product-Manager-Skills/tree/cfcb697f14b8891d8b3ec43c16c3547df3e70e13)는 CC BY-NC-SA 4.0이다. 해당 자료의 문장·템플릿·코드를 복제하거나 번역해 배포하지 않았다.
- PM 스킬은 사용자 요청의 문제·근거·요구사항·검증 연결을 기준으로 새로 설계했다. 외부 저장소의 개별 파일·제3자 자산 전체는 검토하지 않았으며, 재작성만으로 법적 적합성이 보장되는 것은 아니다.

- `scripts/office_templates/`의 기본 서식 사본은 python-pptx 1.0.2(Copyright (c) 2013 Steve Canny, MIT)와 python-docx 1.2.0(Copyright (c) 2013 Steve Canny, MIT) 배포본에서 가져왔다. 라이브러리 서식이 손상된 환경의 대체용이며 base64 텍스트로 보관한다.

## 증거 장부와 스키마 명시 (2026-11-27, 1.29.0)

- `build_evidence_ledger.py`, `--ledger` 모드, 시험은 이 저장소의 요구와 Claude Code stream-json의 관찰된 이벤트 구조(이 저장소의 `activation_check.py`가 이미 읽는 형식)를 바탕으로 처음부터 작성했다. 제안서 단계에서 외부 저장소의 검사기 코드를 참고하지 않았고 외부 문장·예시·코드를 복제하지 않았다.
- 이번 작업에서 ProposalSkills 저장소는 읽지도 수정하지도 않았다. 이전 단계의 읽기 전용 참고 기록은 위 2026-11-27 절을 따른다.
- 재작성과 출처 기록만으로 저작권 적합성이나 제3자 권리를 보증할 수 없다.

## 장부의 Codex·Grok 지원 (2026-11-27, 1.30.0)

- Codex·Grok 로그 구조는 이 PC에서 각 CLI를 직접 실행해 얻은 실행 로그에서 관찰한 필드 이름만 사용했다. 외부 저장소의 코드·문서·예시를 참고하거나 복제하지 않았다. 로그 원문은 저장소에 넣지 않았고 시험의 이벤트 값은 가상이다.
- 재작성과 출처 기록만으로 저작권 적합성이나 제3자 권리를 보증할 수 없다.

## 프롬프트 작성 요령 반영 (2026-11-28, 1.31.0)

- 사용자가 붙여 넣은 외부 글의 아이디어(무엇을·얼마나·어떻게 확인할지의 구분, 에포트, 강조어 줄이기, 작업을 스킬로 남기기)를 참고해 문장을 새로 썼다. 글의 문장, 예시 프롬프트, 표를 복제하지 않았다. 함께 붙여 넣은 저장소 목록은 열어 보거나 받지 않았고 어떤 내용도 가져오지 않았다.
- 재작성과 출처 기록만으로 저작권 적합성이나 제3자 권리를 보증할 수 없다.

## AI-Harness 재대조 (2026-11-28, 1.32.0)

- 원본: 저장소 소유자의 AI-Harness, 커밋 `b8037ea`, 루트 라이선스 MIT. 반영 방법은 모두 **아이디어만 참고해 새로 구현**이다. 원본은 Node.js, 이 저장소의 구현은 Python이며 원본의 코드·주석·문장·시험을 복사하지 않았다.
- 참고한 원본 파일: `scripts/secret-scan.js`, `scripts/skill-audit.js`, `scripts/evidence-redact.js`, `scripts/test-summary-gate.js`, `tests/instruction-skill-drift.test.js`, `.github/workflows/ci.yml`, `CLAUDE.md`, `docs/CHANGELOG.md`. 원본 주석은 이 파일들이 제3자 코드 없이 새로 작성됐다고 적고 있으나 이 저장소에서 따로 확인하지는 않았다.
- 토큰의 접두어와 길이, 파일 형식의 머리말 바이트는 공개된 형식 사실이다. 정규식은 이 저장소에서 다시 썼다.
- 원본의 채택 장부에 UNVERIFIED나 별도 표기 조건으로 적힌 제3자 자료, 원본 스킬의 본문, 훅의 본문은 가져오지 않았다.
- CI의 액션 커밋 SHA는 원본에서 옮기지 않고 각 액션 저장소의 태그를 직접 조회했다(`actions/checkout` v4, `actions/setup-python` v5, `actions/setup-node` v4).
- 재작성과 출처 기록만으로 저작권 적합성이나 제3자 권리를 보증할 수 없다.

## 전체 소스 분석 후속 수정 (2026-11-29, 1.33.0)

- 이번 수정은 모두 이 저장소에서 새로 쓴 코드와 문장이다. 외부 코드·문장·파일을 가져오지 않았다.
- **EPSS 보조 자료(개인 GitHub 저장소의 CSV 미러)**: 2026-11-29에 `gh api repos/<소유자>/epss`로 조회한 메타데이터에서 license는 null, archived는 false였다. 저장소 파일을 열어 라이선스 문서를 찾아보지는 않았다. 이 저장소는 그 자료를 복사하거나 포함하지 않으며, `epss_kev.py`가 사용자의 실행 환경에서 해당 CVE의 CSV 한 개를 조회할 뿐이다. 라이선스가 확인되지 않았으므로 기본 동작에서 뺐고 `MYWAY_EPSS_MIRROR=1`을 준 경우에만 조회한다. EPSS 점수의 원 제공자는 FIRST이며 기본 경로는 FIRST의 공개 API다.
- 스킬 감사의 라이선스 규칙을 배포 도구와 같게 맞췄다. 스킬의 라이선스 본문 파일 이름은 `LICENSE`이고, `license`를 선언한 스킬은 그 파일을 가져야 한다. 이 검사는 표기와 파일의 일치만 보며 권리 보유를 보증하지 않는다.

## 두 번째 전체 조사 후속 수정 (2026-11-29, 1.34.0)

- 이번 수정은 모두 이 저장소에서 새로 쓴 코드와 문장이다. 외부 코드·문장·파일을 가져오지 않았고 새 의존성도 없다.
- 라이선스 본문 사본의 일치를 다시 확인했다: 루트 `LICENSE`, `plugins/myway/LICENSE`, `visual-design/scripts/LICENSE`는 바이트가 같고(Apache-2.0), `document-authoring/LICENSE`와 `visual-design/LICENSE`는 서로 같다(MIT). 이 확인은 사본의 일치만 보며 권리 보유를 보증하지 않는다.

## 실측과 배포 관리 보강 (2026-11-29, 1.35.0)

- 새로 추가한 `CHANGELOG.md`, `SECURITY.md`, `.github/dependabot.yml`, `docs/archive/README.md`는 이 저장소에서 새로 쓴 것이다. 외부 문서나 템플릿을 복사하지 않았다.
- 실측에서 얻은 모델 응답과 실행 로그는 저장소에 넣지 않았다.

## 식별자 경계 수정 (2026-11-30, 1.36.0)

- 이번 수정의 정규식, 함수, 시험은 모두 이 저장소에서 새로 썼다. 외부 코드·문장·파일을 가져오지 않았고 새 의존성도 없다.
- 사용자가 전달한 검토 요청문은 다른 저장소(ProposalSkills)의 변경을 설계 원칙의 출처로 언급한다. 그 변경의 코드와 diff는 **열어 보지 않았다**. 요청문에 적힌 원칙(ASCII 식별자와 Unicode 자연어의 경계 분리, 문맥에 따른 오탐 방지)만 참고했다.

## 식당 평가 스킬 작성 (2026-12-12, 1.39.0)

`restaurant-review`의 모든 문장은 이 저장소에서 새로 썼다. 참고한 자료와 판정은 아래와 같다. 원문 문장·코드·파일은 복사하지 않았고, 새 스킬 폴더와 세 저장소의 Markdown(1,177개)을 40자 창으로 기계 대조해 일치 0건을 확인했다.

| 자료 | 확인한 버전 | 라이선스 | 반영 방법 |
|---|---|---|---|
| FORKPIN 공개 안내(`forkpin.kr/agent`, `forkpin.kr/llms.txt`) | 2026-12-12 열람 | 별도 이용 조건·데이터 라이선스 표기 없음 | API 호출 방법과 응답 필드의 의미(사실)만 새 문장으로 정리. 페이지 문장을 옮기지 않음 |
| `nomadamas/k-skill`(커밋 4e3bb06) | `bccard-eatpl-search`, `kakao-bar-nearby`, `kakao-map`, `naver-blog-research`, `mfds-food-safety`의 `SKILL.md`·`instruction.md` | MIT(프록시 디렉터리는 AGPL-3.0-only) | 개념만 새 문장으로 반영: 위치를 추정하지 않고 묻기, 공식 API 값과 상세 화면 값의 구분, 평점 조회 실패 시 다른 지점 값으로 채우지 않기, 차단·캡차 시 링크까지만, 결제 기반 백분위(낮을수록 상위)와 영업 예상 시간의 해석, 개인 단건 조회 원칙, 섭취 후 증상에서 위험 신호 우선. AGPL 프록시 코드는 열람·반입하지 않음 |
| `kirvahe/restaurant-skill`(커밋 e2175e7) | `SKILL.md`, `references/source-confidence.md`, `references/occasion-taxonomy.md`, `local-critics.md`의 한국 절 | MIT | 개념만 새 문장으로 반영: 근거 수준 등급(A·B·C), 평점은 필터가 아닌 정보와 부풀리는·누르는 요인, 수상은 현재 영업을 보증하지 않음, 목적을 먼저 추론하고 반반일 때만 묻기, 부정 후기 탐색, 약한 후보로 채우지 않기, 제외 사유 한 줄. 한국 절의 서비스 목록은 낡은 항목(종료된 앱)이 있어 쓰지 않음. 출처가 인용한 외부 연구 수치는 확인하지 않아 쓰지 않음 |
| `uyeong/eats-radar`(커밋 c3f6eb5) | 저장소 구성과 `skill/SKILL.md` | 라이선스 파일·표기 없음(권리 유보로 봄) | 복사·재구현하지 않음. 티맵 공식 API에 인기 순위가 있다는 사실만 참고해 "공식 문서에서 키·요금 조건을 먼저 확인"으로 적음. 지도 사이트 브라우저 수집 방식은 기각 |

- 위 세 저장소는 이 저장소 밖의 별도 디렉터리에 얕게 복제해 읽기만 했고, 그 경로에서 파일 쓰기나 git 쓰기 명령을 실행하지 않았다.
- MIT 자료라도 저장소 방침(`docs/compound-log.md` 2026-11-02: MIT는 개념만 재작성하고 출처를 기록)에 따라 원문을 옮기지 않고 개념만 재작성했으므로 MIT 고지 동봉 대상이 아니다. 이 판단은 문장 대조 결과에 근거하며 법률 검토가 아니다.

## 능동 점검 스킬 작성 (2026-12-12, 1.40.0)

원문과 코드를 복사하지 않고 개념만 새 문장으로 썼다. 로컬 사본이 없어 40자 대조는 하지 않았다(**NOT VERIFIED**).

`proactive-check`의 출처다. 위 세 곳은 LICENSE 앞부분을 직접 확인했고, AutoGPT는 조사 보고 기준이다.

| 출처 | 라이선스 | LICENSE 확인 시점 HEAD | 반영한 개념 |
|---|---|---|---|
| langchain-ai/open-swe | MIT | c2c0b120e4 | 켠 경우만 동작, 승낙 후 실행, 거절한 제안 반복 금지, 원천 재확인 |
| openclaw/openclaw | MIT | 510e0e560e | 알릴 것만 알리기, 반복 위임의 범위·승인·중단 조건 |
| rlaope/oh-my-hermes | MIT | d42e580fb4 | 꺼진 상태로 제시, 값싼 변화 감지 |
| Significant-Gravitas/AutoGPT 플랫폼 폴더 | PolyForm Shield(개념만, 열람 커밋 미기록) | - | 못 읽은 원천을 보고에 적기 |

본문 열람 커밋은 조사 보고에 openclaw `d0317e6210`, oh-my-hermes 트리 `d42e580`으로 남아 있고 open-swe는 기록이 없다. nanobot 고유의 개념은 따로 반영하지 않았다.

## AI-Harness 재대조 (2026-12-12)

- 원본: 저장소 소유자의 AI-Harness, `main` 커밋 `4e142634a3`. 루트 `LICENSE`는 MIT(2026 yjj3019), `skills/design-evidence-harness`는 별도 MIT 고지. 위의 Apache-2.0 표기는 당시 커밋의 기록이다.
- GitHub API로 읽기만 했고 로컬에 복제하지 않았다. 코드·문장·시험을 복사하지 않고, 결함 형태와 요구만 참고해 이 저장소의 Python으로 새로 썼다.
- 참고 파일: `.claude/hooks/block-destructive.sh`, `scripts/secret-scan.js`, `scripts/skill-audit.js`, `scripts/test-summary.js`, `tests/run-all.sh`, `docs/eval-set/`, `docs/practice/host-pilot-2026-11-25/`, `docs/practice/korean-naturalness-2026-11-23/`.
- 원본과의 40자 창 대조는 실행하지 않았다(NOT VERIFIED).
- 전수 재조사에서 추가로 참고한 파일: `scripts/context-contract.js`, `scripts/task-graph.js`, `tests/hooks.test.sh`, `docs/CHANGELOG.md`, `docs/compound-log.md`. 모두 요구와 결함 형태만 참고했고 복사하지 않았다.

## OpenShift·Ansible 스킬 작성 (2026-12-12, 1.42.0)

아래 문단과 표는 인계 문서(기준 커밋 115a08f)의 기록이며 이 환경에서 재확인하지 않았다. "이 저장소에서 새로 썼다", "이번 작업"은 초안 작성 환경을 말한다.

`openshift-ops`와 `ansible-review`의 모든 문장은 이 저장소에서 새로 썼다. 외부 저장소의 파일을 복제하거나 복사하지 않았고 개념만 참고했다. 로컬 사본이 없어 40자 창 대조는 하지 않았다(**NOT VERIFIED**).

| 자료 | 라이선스 | 반영 방법 |
|---|---|---|
| Red Hat OpenShift Container Platform 4.19·4.20 문서(docs.redhat.com) | 문서 이용 조건에 따름 | 명령·옵션·파일 경로 같은 사실만 확인해 새 문장으로 적음. 문단을 옮기지 않음 |
| Red Hat Ansible Automation Platform 2.5·2.7, RHEL 9 문서 | 같음 | ansible-builder, 사설 허브, 문법 검사·vault 사실 확인 |
| docs.ansible.com(ansible-galaxy, check mode, logging, ansible-lint 프로필) | 문서 이용 조건에 따름 | 옵션의 동작(사실)만 확인 |
| openshift/agentic-skills | Apache-2.0(이전 분석 문서 기준) | 클러스터 점검·업데이트 스킬을 나누는 구성 개념만 참고 |
| openshift/openshift-mcp-server | Apache-2.0(이전 분석 문서 기준, 이번에 다시 확인하지 않음) | must-gather 아카이브를 오프라인으로 읽는 기능이 있다는 사실만 참고. 의존하지 않음 |
| akin-ozer/cc-devops-skills | Apache-2.0(이전 분석 문서 기준, 이번 조회는 제한으로 실패) | 검사 도구가 없을 때 미실행으로 적는 개념만 참고 |
| leogallego/ai-skills-ansible | GPL-3.0 | 열람·반입하지 않음. 링크 수준 참고 |

- 라이선스 표기 중 "이전 분석 문서 기준"은 이번 작업에서 LICENSE 파일을 다시 열어 보지 않았다는 뜻이다(**NOT VERIFIED**).

2026-12-13 추가 대조(1.42.0): docs.redhat.com의 OCP 4.18~4.21 업데이트·지원·릴리스 노트·폐쇄망 문서와 docs.ansible.com의 컬렉션·vault·check mode·navigator·molecule·lint 문서에서 사실만 확인해 새 문장으로 적었다. 원문과의 문장 대조는 하지 않았다(**NOT VERIFIED**).

검사기의 스킬 폴더 밖 참조 검사와 긴 참조 파일 목차 규칙(1.42.0): 인계 문서가 근거로 든 것은 `redhat-developer/agentic-skills`(MIT)의 자체 완결성 검사와 Claude의 스킬 작성 모범 사례 문서다. 두 자료는 이 환경에서 열지 않았고(**NOT VERIFIED**), 코드 없이 요구만 받아 새로 구현했다.

## 디자인·개발 지침 참고 (2026-12-14, 1.45.0)

아래 자료의 개념을 참고해 한국어로 새로 썼다. 문장·코드·예시·자산은 복사하지 않았다. 라이선스는 GitHub 저장소 정보 기준이다. 지침 파일은 하위 에이전트(haiku)가 읽었고 일부 파일은 앞부분만 읽었다. 커밋은 2026-12-14에 확인한 HEAD다.

- obra/superpowers@522986da(MIT): systematic-debugging, test-driven-development, verification-before-completion
- mattpocock/skills@dc4eb4d7(MIT): diagnosing-bugs, tdd
- addyosmani/agent-skills@57d90c8b(MIT): debugging-and-error-recovery, api-and-interface-design, deprecation-and-migration
- flohoeller/affectui@137c5ad0(MIT): SKILL.md, checklist.md
- jakubkrehel/skills@f8457b0f(MIT): better-motion, better-typography, better-colors, viewport-audit
- pbakaus/impeccable@e6b98ead(Apache-2.0): audit, critique-rubric, craft-floor
- remotion-dev/skills@95b307d6: 라이선스 파일이 없어 아이디어만 참고했다.
- Anthropic 공학 글 migrating-api-to-rust, building-c-compiler: 대조 방법의 개념만 참고했다.

1.46.0에서 `openshift-ops`와 `ansible-review`를 제거했다(D-074). 위 기록은 1.42.0~1.45.0 배포본에 대한 것이다.

1.47.0에서 `product-management`를 제거했다(D-075). 이 스킬에 관한 위 기록은 1.46.0까지의 배포본에 대한 것이다.

1.48.0에서 `rhel-cve/scripts/evr_compare.py`를 더했다. rpm(GPL)의 소스나 시험표를 옮기지 않고, rpm-version(7) 설명(rpm.org, 2026-12-15 열람)의 비교 규칙을 보고 조각 나누기 방식으로 새로 구현했다. 시험 정답(`tests/fixtures/rpm_vercmp_6.0.2.tsv`)은 이 저장소가 정한 문자열 쌍을 설치된 `rpm` 6.0.2로 실행해 얻은 출력이며 rpm의 시험표가 아니다. `prompt-engineering/scripts/check_skill_md.py`의 제한 값은 Agent Skills 사양과 Claude Code 문서(2026-12-15 열람)를 읽고 값만 적었다. 두 문서의 본문은 옮기지 않았다. `parity_run.py`는 외부 자료 없이 새로 썼다.

## 2026-12-16 외부 저장소·글 조사와 검사기 5개 작성 (1.51.0)

- 조사한 자료(GitHub API의 SPDX 값, 2026-12-15): AGPL-3.0 `iron-laws`·`MROffice`·`dashi-ppt-skill`, GPL-3.0 `blender-plugin`, MIT `ref-to-pptx-skill`·`agent-skills`·`apple-design-skill`·`rederive`·`FreeHand`·`ui-ux-pro-max-skill`·`huashu-design`·`codex-ppt-skill`, Apache-2.0 `demolab`·`stitch-skills`·`archify`. 웹 글 7건과 PatternFly 사이트는 사실·아이디어만 읽었다. 저장소는 클론하지 않고 API로 읽었으며 외부 코드를 실행하지 않았다.
- 새로 쓴 것: `code-review/scripts/check_diff_weakening.py`, `incident-rca/scripts/check_rca_report.py`, `evidence-first/scripts/check_citations.py`, `visual-design/scripts/check_contrast.py`, `office-docs/scripts/check_pptx_geometry.py`와 시험 5개. 어느 외부 파일의 코드·정규식·문구·데이터 표도 옮기지 않았다. WCAG 대비 공식은 W3C 사양의 공개 수식이다.
- 아이디어만 참고한 것: 종료 코드로 '검토 미실시'를 구분하는 구조(`agent-skills`의 바닥선 가드 문서, MIT), 점검 엔진과 별개 코드가 숫자를 다시 계산하는 설계(`iron-laws`, AGPL: 개념만), 인용 위치를 grep으로 확인하는 절차(`rederive`, MIT), 계약 기반 기하 감사·전면 이미지 탐지(`ref-to-pptx-skill`, MIT; `dashi`·`MROffice`는 AGPL이라 개념만).
- 쓰지 않은 것: `huashu-design`(2026-05에 개인용 제한 라이선스에서 MIT로 바뀐 것을 확인했으나 재라이선스의 법적 효력은 검증하지 못함)과 PatternFly(사이트 본문·Red Hat 상표·글꼴 약관 미확인)는 구현에 쓰지 않았고 아이디어 차용에 한정한다. `apple-design-skill`의 HIG 전문은 Apple 저작물이라 MIT 범위 밖이다. `dashi-ppt-skill`은 하위 패키지가 독점 라이선스이고 문서 간 표기가 달라 쓰지 않는다.
- NOT VERIFIED: 각 저장소 이력 전체와의 문자열 대조(새 코드가 짧고 구조가 다르며 외부 파일을 열어 둔 채 쓰지 않았다는 점에 근거), 법률 의견 아님.

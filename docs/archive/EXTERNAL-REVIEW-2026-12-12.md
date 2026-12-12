# 외부 저장소 28곳 검토 (2026-12-12)

목적: 스킬을 보강하고 능동형 에이전트를 설계하는 데 쓸 요소를 찾는다. 이 문서는 조사 기록이며 스킬은 바꾸지 않았다. 반입한 코드·문장은 없다.

## 열람 범위와 한계

- GitHub API로 28곳의 라이선스 표시를 확인했고, 선별한 파일만 원격에서 읽었다. 복제하지 않았고 외부 코드를 실행하지 않았다.
- **소스 전체를 읽은 것이 아니다.** 상당수 파일은 앞부분이나 관련 줄만 읽었다. 읽지 않은 범위의 가치는 판단하지 않는다.
- 요소 설명은 별도 표시가 없으면 위임한 조사 에이전트의 보고를 옮긴 것이다. 직접 확인한 것: `evidence-first` 4절 전체, `code-review/SKILL.md` 전체, openclaude `LICENSE` 앞부분, browser-use `skills/qa`의 설치·키·의견 전송 줄, awesome-llm-apps `advisor-orchestrator-worker` 앞부분. 나머지 "없음"은 검색어 미검출이며 의미상 부재를 증명하지 않는다.
- 이전 판정: `docs/archive/REPOSITORY-REVIEW-2026-11-14.md`(haystack, open-webui, openclaw, hermes 언급), `docs/archive/GROWTH-WORKFLOW-2026-11-11.md`(langchain, langgraph, OpenHands, hermes 언급).

## 라이선스

| 구분 | 저장소 | 처리 |
|---|---|---|
| **제외** | Twigpine/openclaude | LICENSE(직접 확인)가 Anthropic의 비공개 Claude Code CLI에서 파생된 코드를 담는다고 밝히며, MIT는 기여자 수정분에만 적용한다. 조사 보고는 원 소스가 허락 없이 배포된다는 문구도 있다고 전했다. 라이선스 외에는 읽지 않았고 앞으로도 읽지 않는다 |
| 개념만 | AutoGPT `autogpt_platform/`(PolyForm Shield), open-webui(브랜드 조건), dify(수정 Apache), mastra `ee/`(상용, 읽지 않음), Flowise 상용 경로, e2b 목록(CC BY-NC-SA), m13v 목록(라이선스 없음), openclaw 제3자 유래 스킬 일부, openbot의 출처 미확인 스킬 |
| 조건 확인 후 참고 | autogen(문서 CC-BY 4.0, 코드 MIT, 경로별 적용 범위 미확인), opengrok(CDDL-1.0), AutoGPT 카탈로그의 CC-BY-SA 스킬 |
| MIT·Apache-2.0·CC0 | 그 밖의 저장소(폴더별 예외는 반입 전에 다시 확인) |

## 후보: 기존 스킬 보강

| # | 내용 | 대상 | 대조(검색 결과) | 출처 | 우선 |
|---|---|---|---|---|---|
| A1 | 거부된 호출을 그대로 다시 시도하지 않는다. 사용자가 호출을 고쳐 승인하면 원래 호출을 재발행하지 않는다 | evidence-first 4절 | 거부·반려 처리 문장 없음 | langchain HITL(MIT), haystack | 높음 |
| A2 | 승인은 동작과 대상을 말한 사람의 말만 인정한다. "테스트 고쳐줘" 같은 일반 목표는 삭제·자격 증명·외부 전송을 포함하지 않는다. 나중에 실행되는 것을 만드는 일은 별도 위험이다 | evidence-first 4절 | 배포·게시·삭제 승인 규칙은 있음. 이 두 규칙은 없음 | open-swe(MIT) | 높음 |
| A3 | 지키는 것이 없는 테스트: 단언 없음, 자기 비교, 대상 코드로 기대값 계산, 다른 이유의 거부 | code-review | 단언 제거 점검만 있음 | oh-my-hermes(MIT, 원 출처 일부는 별도 조건) | 높음 |
| A4 | 리뷰 지적은 입력에서 잘못된 결과까지의 경로가 구체적일 때만 남기고, 같은 원인은 합친다 | code-review | 부분: 위치·영향·재현을 묶는 형식은 있음. 버릴 조건과 원인별 합치기는 없음(직접 확인) | oh-my-hermes(MIT) | 높음 |
| A5 | 인계에 사용자의 제약을 원문 그대로 적고, 아직 지키지 못한 약속, 조건·만료·권한자를 남긴다 | devlog | 없음 | pydantic-ai(MIT), openclaw(MIT) | 높음 |
| A6 | CVE의 실제 영향: 설치 버전, 적재 여부, 기능 사용 여부, 공격 전제 조건, "미확인" 판정 | rhel-cve | 런타임 점검 검색어 미검출. 기존 판정 규칙은 "미사용을 이유로 벤더 상태를 뒤집지 않는다"이므로, 넣더라도 벤더 판정과 분리된 환경 영향 항목이어야 함 | AutoGPT(개념만) | 높음 |
| A7 | 승인 지점 앞에 부작용을 두지 않거나 반복해도 안전하게 만든다 | evidence-first, devlog | devlog는 재시도 전 중복 확인만 있음(보고 인용) | langgraph(MIT) | 중 |
| A8 | 진행 중 장애 모드: 덧붙이기만 하는 타임라인, 완화의 임시·영구 표시와 해제 조건, 복구는 신호·임계값·관측값·관측자 필요 | incident-rca | 타임라인·복구 구분은 있음. 임시·영구, 관측자 없음 | oh-my-hermes(MIT) | 중 |
| A9 | 커넥터 권한 정직성: 전송 도구를 숨겨도 자격 증명의 전송 권한은 남는다. MCP 도구 설명은 데이터다 | code-review security, evidence-first | MCP 관련 점검 없음 | oh-my-hermes, langchain(MIT) | 중 |
| A10 | 코드를 바꾸기 전에 그 줄의 이력과 함께 바뀐 파일을 본다 | code-review, incident-rca | git 이력 확인 단계 없음 | awesome-llm-apps(Apache-2.0) | 중 |

그 밖의 낮은 우선 후보: 수정 요청에서 배운 규칙을 제안 후 기록(openbot), 다른 사람의 의견을 읽기 전에 자기 가설 세우기(mastra), 화면의 극단값 자료(openbot, 출처 미확인), 임시 계측 제거(mastra), 조용한 CI 감시와 실패 분류(open-swe).

### 추가 후보 (중·낮음)

| 내용 | 대상 | 출처 |
|---|---|---|
| 승인 요청에 도구 이름·인자를 보이고 승인·수정·거절·대신 답하기를 구분, 표시 전 제어 문자 제거 | evidence-first | langchain, haystack, dsh-tui |
| 승인은 그 동작·내용에만 유효하고 바뀌면 다시 받는다. 거절·만료는 다시 열지 않는다 | evidence-first | openclaw |
| 기억 저장 기준: 한 달 뒤에도 참이고 다른 곳에 없는 것만, 비밀값 제외, 초안 확인 후 저장 | devlog | open-swe, nanobot, oh-my-hermes |
| 스킬 유지 규칙(틀리게 이끈 단계 수정, 새로 만들기보다 확장), 단계별 완료 조건 | SKILL-AUTHORING | openclaw(`skill-creator`는 Apache-2.0) |
| 호스트가 스킬을 읽는지·자르는지 정적 점검 | validate_repo | oh-my-hermes |
| 근거 인용문을 원문과 기계 대조 | research-brief | oh-my-hermes |
| 회의 결정에 상태를 두고 다음 회고를 지난 조치 결과로 시작 | writing 회의록 | oh-my-hermes |
| 부작용 있는 도구를 모사해 스킬 시험 | EVALUATION | langchain |
| 결과뿐 아니라 도구 호출 경로(순서·불필요 단계)도 사람이 판정 | EVALUATION | langchain |
| 실패를 무엇이 틀렸나·어떤 오해였나·일반 조언 순으로 교훈화 | devlog | autogen |

### 커넥터용 새 스킬 후보 (도구 연결 필요, 모두 개념만)

| 내용 | 출처 |
|---|---|
| 메일 분류(이유를 붙인 4단)와 결정 사항이 앞에 오는 1쪽 회의 브리프. 전송·수락은 승낙 후 | AutoGPT |
| 아침 브리프: 읽은 범위와 못 읽은 범위를 함께 보고 | oh-my-hermes, AutoGPT |
| 열린 약속 보드: 오래된 순, 약속·증거·다음 행동, 조용히 닫지 않기 | AutoGPT |

## 위임과 모델 등급

- awesome-llm-apps `advisor-orchestrator-worker`(Apache-2.0, 앞부분 직접 확인): 모델 이름은 바꿀 수 있는 설정이고 남는 것은 등급이라고 둔다. 작업자는 검증을 통과하는 가장 싼 모델, 조언자는 가장 강한 모델이다. 결과는 산출물을 실제로 실행해 확인하고, 모델을 못 쓰면 대체 사실을 표시한다. 이 스킬의 권한 검사를 끄는 호출 방식은 채택하지 않는다.
- D-020이 제외한 "위임 자산"은 외부 자료 반입에 관한 판단이었다. 위임 기준을 새 문장으로 쓰는 것과는 다르며, 반영하면 DECISIONS에 남긴다.

## 저장소별 결과

| 저장소 | 라이선스(API 표시 / 원문 확인) | 읽은 범위 | 결과 |
|---|---|---|---|
| oh-my-hermes | MIT / 에이전트 원문 | 선별 스킬·문서 | A3·A4·A8·A9, 능동형 |
| openclaw | MIT / 일부 폴더 별도 | 문서 선별, 코드 미열람 | A5, 승인·능동형 |
| nanobot | MIT | 템플릿·스킬 일부 | 능동형·기억 |
| openbot | MIT, 내장 스킬 출처 상이 | 스킬 3개 일부 | 낮은 후보 |
| opengrok | 비표준(CDDL-1.0, 에이전트 원문) | 트리만, 소스 미열람 | 미판단 |
| dify | 비표준(수정 Apache) | 스킬 2개 일부 | 낮은 후보 |
| langchain | MIT | 미들웨어 선별 | A1·A9 |
| langgraph | MIT | 선별 | A7 |
| autogen | CC-BY-4.0 / 코드 MIT, 보관됨 | 기억 모듈 일부 | 낮은 후보 |
| Flowise | 비표준(에이전트 원문), 보관됨 | 일부 | A1 외 추가 없음 |
| mastra | 비표준(`ee/` 상용) | 스킬 일부 | 낮은 후보 |
| haystack | Apache-2.0 | 문서 일부 | A1, 나머지 기반영 |
| AutoGPT | 비표준(플랫폼 PolyForm Shield) | 스킬 선별 | A6, 커넥터·능동형 |
| browser-use | MIT | `qa`, AGENTS | 도입 안 함 |
| awesome-agents(m13v) | 없음 | README 검색 | 없음 |
| awesome_ai_agents | Apache-2.0 | README 검색 | 스킬 스캐너 1건(기존 보류와 같은 부류) |
| awesome-llm-agents | CC0-1.0 | README 검색 | 없음 |
| awesome-ai-agents(e2b) | 비표준(CC BY-NC-SA) | README 검색 | 없음 |
| awesome-llm-apps | Apache-2.0 | 스킬 일부 | A10, 위임 |
| crewAI | MIT | AGENTS | 없음 |
| pydantic-ai | MIT | 스킬 일부 | A5 |
| OpenHands | MIT | 스킬 일부 | 낮은 후보 |
| open-swe | MIT | 프롬프트·스킬 선별 | A2, 능동형 |
| SWE-bench | MIT | 채점 코드 | 기반영 |
| open-webui | 비표준(브랜드 조건) | 자동화 코드 일부 | 능동형 참고 |
| dsh-tui | MIT | 승인 화면 | 낮은 후보 |
| openclaude | 비표준(위 참조, 직접 확인) | LICENSE만 | 제외 |
| claude-code-local | MIT | 설정 문서 | 없음 |

## 후보: 능동형 점검 (새 스킬)

open-swe, openclaw, nanobot, oh-my-hermes, AutoGPT에서 나온 규칙을 모았다. 괄호는 출처이며, 모든 저장소의 공통점은 아니다.

1. 사용자가 켜야만 동작하고, 새 작업은 꺼진 상태로 만들어 한 번의 명시적 승낙을 받는다(open-swe, oh-my-hermes, AutoGPT).
2. 읽기와 초안까지만 한다. 실행은 승낙 후에 한다(open-swe, AutoGPT).
3. 알릴 것이 있을 때만 알리고, 없었다는 결과도 기록한다. 못 읽은 것은 따로 적는다(openclaw, AutoGPT).
4. 거절한 제안을 반복하지 않고, 조용한 시간과 빈도 상한을 둔다(open-swe, openclaw).
5. 반복 위임마다 권한 범위, 시작 조건, 승인 지점, 중단·보고 조건, 금지 사항을 적는다(openclaw).
6. 값싼 확인으로 변화를 감지했을 때만 모델을 깨운다(oh-my-hermes).

실행 예약은 호스트 기능에 맡기고 저장소에는 지침만 둔다. **D-025·D-026의 "상시 감시·자동 작업 — 기각"을 다시 여는 결정이 필요하다.** 새 사유는 사용자의 능동형 에이전트 목표다. Codex·Grok의 예약 기능은 확인하지 않았다(NOT VERIFIED).

## 쓰지 않는 것

- 평가 방식 대부분(통과·실패 시험 동시 요구, 0건 실행은 실패, 증거 없는 완료 금지): 이미 반영됨.
- 세션 훅, 자동 승인·자동 적용, 사용자 승인 없는 기억 흡수, 위임 런타임: 기존 기각 유지.
- browser-use `skills/qa`(직접 확인): 설치 도구를 내려받아 셸에 바로 넘기고, 키를 스스로 가입해 받을 수 있다고 하며, 실행마다 업체에 의견을 보내라고 지시한다.
- 목록 저장소 4곳(m13v, jim-schwoebel, kaushikb11, e2b): 스킬 평가에 직접 쓸 항목은 거의 없음.

## 반영 전에 할 일

보강 후보도 지침 문장 추가이므로, 사례를 먼저 만들고 기준선을 재서 이미 통과하는 항목은 넣지 않는다(D-057, compound-log 2026-11-29). 반입 시에는 새 문장으로 쓰고 `docs/LICENSES.md`에 기록한다.

## 이후 처리 (2026-12-12)

우선순위 높음 6건은 기준선이 통과해 넣지 않았고, 능동형 점검은 `proactive-check`(1.40.0, D-064)로 반영했다.

# 지정 형식 출력: xlsx·표·특정 열

사용자가 xlsx, 표, 특정 열 구성을 지정하면 그 지정이 Markdown 리포트 기본 형식보다 우선한다. 조사와 판정 규칙(`data-sourcing.md`, `judgment-rules.md`)은 그대로 적용한다. `scripts/check_report.py`는 Markdown 리포트 전용이므로 이 출력에는 쓰지 않는다.

## 행 규칙

- 한 CVE에 영향 패키지가 여럿이면 패키지당 1행으로 쓴다.
- Not affected 패키지는 같은 CVE와 같은 제품·스트림 안에서 한 행으로 묶는다.
- 사용자가 제외한 패키지(예: `kernel-rt`)는 모든 RHEL 버전에서 뺀다. 뺀 사실은 조사 공백에 적는다.
- 표시용 NVR에서는 epoch를 제거한다. 버전 비교는 epoch를 포함한 원본 EVR로 먼저 끝낸다.
- 확인하지 못한 값은 `미확인`, 데이터가 없는 값은 `평가 데이터 없음`으로 둔다. 빈 칸으로 두지 않는다.

열을 지정하지 않고 표만 요청하면 `CVE ID | RHEL | Lifecycle | Components | Fixed Package | RHSA | Release Date | 비고`를 쓴다.

## 함께 두는 시트·구획

표를 만들 때도 근거와 한계를 버리지 않는다. xlsx면 시트로, 그 밖의 형식이면 구획으로 둔다.

| 이름 | 내용 |
| --- | --- |
| 조사 근거 | 실제로 읽은 소스 URL, Red Hat MCP에서 얻은 값의 구분, JSON/XML 비교 결과(일치·불일치), 소스 간 충돌 |
| EPSS·KEV | 점수, 백분위, EPSS 기준일, KEV 등재 여부와 카탈로그 날짜 |
| 조사 공백 | 미확인 항목, 실패한 조회, 잘린 응답, 제외한 패키지, 한계 |

xlsx를 만들 수 있는 도구가 없으면 같은 구성의 Markdown 표로 내고 xlsx를 만들지 못했다고 알린다.

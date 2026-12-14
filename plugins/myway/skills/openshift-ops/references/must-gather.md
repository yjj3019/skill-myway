# must-gather·inspect 아카이브 분석

확인 기준: OpenShift Container Platform 4.19 문서(Support 장 "Gathering data about your cluster", Postinstallation configuration의 이미지 설정 절). 다른 버전에서는 해당 버전 문서로 다시 확인한다.

## 1. 수집

사용자가 실행하거나 승인 뒤에 실행한다. `oc adm must-gather`는 클러스터에 수집용 파드를 만든다. `oc adm inspect`가 파드를 만든다는 설명은 4.20 문서에서 찾지 못했다(미확인). 어느 쪽이든 클러스터 자료가 밖으로 나온다.

| 상황 | 명령 | 비고 |
|---|---|---|
| 기본 수집 | `oc adm must-gather` | 결과 폴더 이름은 `must-gather.local`로 시작한다 |
| 수집 위치 지정 | `oc adm must-gather --dest-dir=<폴더>` | |
| 시간 범위 제한 | `--since=<기간>` 또는 `--since-time=<RFC3339 시각>` | 둘 중 하나만 쓴다 |
| 감사 로그 | `oc adm must-gather -- /usr/bin/gather_audit_logs` | 기본 수집에 들어가지 않는다 |
| 특정 자원만 | `oc adm inspect <자원>` | must-gather가 실패할 때 대안 |

### 폐쇄망 수집

기본 must-gather 이미지는 외부 레지스트리를 가리킨다. 폐쇄망에서는 미러된 릴리스의 must-gather 이미지를 쓴다.

1. 미러 레지스트리의 CA를 클러스터가 신뢰하는지 확인한다(이미지 설정의 `additionalTrustedCA`). 설정 변경이면 승인 뒤에 한다.
2. `oc import-image is/must-gather -n openshift` (변경: 이미지 스트림을 가져온다)
3. `oc adm must-gather --image=$(oc adm release info --image-for must-gather)`

Operator 전용 수집 이미지는 그 Operator 문서가 정한 이미지를 미러한 뒤 `--image`로 지정한다. 이미지 이름은 Operator 문서에서 확인하고 짐작하지 않는다.

## 2. 아카이브 읽기 전 확인

- 트리 구조를 먼저 본다. 예: `find <폴더> -maxdepth 4 -type d | head -50`. 최상위 아래에 수집 이미지 이름으로 된 하위 폴더가 생기는 경우가 많지만 문서로 확인하지 못했다(미확인). 실제 트리를 기준으로 경로를 적는다.
- `cluster-scoped-resources/`와 `namespaces/`가 있는지 본다. 없으면 수집이 중간에 실패했을 수 있다. 수집 로그나 사용자에게 확인한다.
- 수집 시각을 정한다. 파일 수정 시각보다 자원 안의 시각 필드(조건의 `lastTransitionTime`, 이벤트 시각)를 근거로 쓴다.
- 아카이브에 풀 시크릿이나 인증서가 들어 있을 수 있다. 결과에 인용하지 않는다.

## 3. 읽는 순서

1. **버전과 업데이트 상태**: `cluster-scoped-resources/config.openshift.io/` 아래 ClusterVersion. 현재 버전, 진행 중인 업데이트, `Failing`·`Progressing` 조건, 업데이트 이력.
2. **ClusterOperator**: 같은 폴더의 clusteroperators. 각 항목의 `Available`, `Progressing`, `Degraded`, `Upgradeable` 조건을 표로 만든다. 조건 항목은 필드 순서가 고정됐다고 가정하지 않고 항목 전체를 읽는다.
3. **노드와 MachineConfigPool**: 노드의 `Ready`·압박 조건, MCP의 `Degraded`·`Updating`과 렌더된 설정 이름. 노드 하나만 다른 설정이면 그 노드의 machine-config-daemon 로그를 본다.
4. **문제 Operator의 네임스페이스**: `namespaces/<operator 네임스페이스>/` 아래 파드 상태, 이벤트, 컨테이너 로그(현재와 이전).
5. **OLM 자원**: Subscription, ClusterServiceVersion, InstallPlan, CatalogSource. CSV의 `phase`가 `Succeeded`가 아니면 그 사유와 InstallPlan을 본다.
6. **인증서·etcd·API 서버**: 앞 단계에서 가리킨 경우에만 깊이 본다.

## 4. 판정

| 수준 | 기준 |
|---|---|
| 높음 | 서로 다른 자원 두 곳 이상이 같은 원인을 가리킨다(예: Operator 조건 메시지와 그 파드 로그) |
| 중간 | 한 곳의 근거만 있다 |
| 낮음 | 시점만 겹친다. 추가 수집 항목을 함께 적는다 |

- Degraded 메시지는 증상이다. 메시지가 가리키는 하위 자원(파드, 노드, 인증서)을 열어 근거를 붙인다.
- 같은 오류가 여러 Operator에 보이면 공통 의존(네트워크, DNS, etcd, 인증서 만료)을 먼저 의심하고 가설로 적는다.

## 5. 결과에 남길 것

- 읽은 경로와 읽지 못한 경로
- 각 발견의 근거 경로(아카이브 기준 상대 경로)와 시각
- 추가로 모을 자료와 그 명령(수집 명령은 승인 필요 표시)

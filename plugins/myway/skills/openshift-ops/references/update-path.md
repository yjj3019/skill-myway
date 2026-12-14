# 업데이트 경로와 Operator 호환성

확인 기준: OpenShift Container Platform 4.19 문서(Updating clusters, Disconnected environments의 업데이트 장)와 4.20 릴리스 문서. 경로·채널·조건은 대상 버전 문서로 다시 확인한다.

## 1. 현재 상태(읽기)

- `oc get clusterversion`: 현재 버전, 채널, 진행 중 업데이트
- `oc adm upgrade`(인자 없음): 사용 가능한 업데이트와 조건부 업데이트, 막는 조건
- `oc get clusteroperators`: `Upgradeable=False`인 항목
- `oc get mcp`: 일시 정지 여부, 갱신 중 여부
- 4.20부터 정식 기능(4.18·4.19 문서에서는 기술 미리보기, 그 이전은 미확인): `oc adm upgrade recommend`로 권장 대상과 알려진 위험을 본다. 읽기 전용이며, 위험을 받아들이는 `--accept`는 사용자가 판단한다.

## 2. 막는 조건

- 마이너 업데이트 전에 모든 `Upgradeable=False` 조건을 해소한다. 조건 메시지가 가리키는 자원을 열어 근거를 붙인다.
- Operator의 CSV에 `olm.maxOpenShiftVersion`이 있으면 그 값보다 높은 마이너로 가는 클러스터 업데이트를 막는다. 해당 Operator를 먼저 호환 버전으로 올린다. OLM v1에서는 `olm` ClusterOperator의 `Upgradeable`이 `False`가 된다(4.20 문서). OLM(Classic)에서 어느 조건으로 보이는지는 찾지 못했다(미확인). 출력에서 직접 찾는다.
- 버전별로 제거되는 API와 관리자 확인(admin-ack) 요구는 대상 버전의 업데이트 준비 문서("Kubernetes API removals")에서 확인한다.
  - 4.19→4.20: `admissionregistration.k8s.io/v1beta1`의 웹훅 구성과 ValidatingAdmissionPolicy 계열이 제거되며, 관리자 확인 없이는 업데이트할 수 없다. 확인 명령은 클러스터 변경이므로 문서의 값을 그대로 제시하고 승인 뒤에 실행한다.
  - 4.20→4.21: 4.21 문서는 Kubernetes API 제거가 없다고 적는다. 관리자 확인이 필요 없다는 뜻으로 읽지 않는다.
  - 그 밖의 버전은 미확인.

## 3. 경로 판단

| 상황 | 판단 |
|---|---|
| 같은 마이너 안 패치 | 채널의 그래프에 간선이 있으면 직접 간다 |
| 한 마이너 올리기(4.y→4.y+1) | 목표 마이너 채널로 바꾸고 그래프가 제시하는 대상으로 간다 |
| 두 마이너 건너뛰기(4.y→4.y+2) | 일반 업데이트로는 할 수 없다. 짝수 마이너 사이의 Control Plane Only 업데이트(이전 이름 EUS-to-EUS)만 워커 재부팅을 한 번으로 줄인다. 그래도 컨트롤 플레인은 중간 마이너를 거친다 |

- 간선이 있는지는 클러스터의 `oc adm upgrade` 출력, 클러스터 안 업데이트 서비스, Red Hat의 업데이트 경로 도구 결과 중 하나로 확인한다. 어느 것도 없으면 경로를 `미확인`으로 둔다.
- 조건부 업데이트(알려진 위험이 붙은 간선)는 위험 설명과 해당 여부를 사용자에게 보여 주고 사용자가 고른다.

### Control Plane Only 업데이트 절차(변경, 승인 필요)

1. `oc adm upgrade channel eus-<4.y+2>`
2. 워커 풀 일시 정지: `oc patch mcp/worker --type merge --patch '{"spec":{"paused":true}}'` (master 풀은 정지할 수 없다)
3. `oc adm upgrade --to-latest`로 4.y+1까지 올리고 완료를 확인한다
4. 다시 `oc adm upgrade --to-latest`로 4.y+2까지 올린다
5. 워커 풀 정지를 풀고 갱신 완료를 확인한다

단계마다 ClusterVersion과 ClusterOperator 상태를 확인하고, 실패 조건이 보이면 다음 단계로 넘어가지 않는다. 워커 풀 정지는 짧게 한다. 정지한 동안 `kube-apiserver-to-kubelet-signer` CA가 교체되면 그 노드에서 `oc debug`·`oc logs`·`oc exec`·`oc attach`가 실패한다(4.20 문서). 허용 일수는 찾지 못했다(미확인).

## 4. Operator 호환성

설치된 Operator마다 표를 만든다: `Operator | 현재 CSV | 구독 채널 | 목표 OpenShift 지원 여부 | olm.maxOpenShiftVersion | 조치`.

- 지원 여부는 Operator의 문서나 수명 주기 정보로 확인한다. 확인하지 못하면 `미확인`으로 둔다.
- 폐쇄망에서는 목표 마이너용 카탈로그와 필요한 Operator 채널이 미러돼 있어야 한다(`disconnected-mirror.md`).
- Operator 업데이트 승인 방식(자동·수동)을 확인한다. 수동이면 InstallPlan 승인이 필요하다(변경).

## 5. 폐쇄망 업데이트

| 방식 | 조건 | 절차 |
|---|---|---|
| 클러스터 안 업데이트 서비스(OSUS) | 그래프 데이터를 미러하고 UpdateService를 배포 | 연결된 클러스터와 비슷하게 채널과 그래프로 업데이트한다 |
| 업데이트 서비스 없음 | 대상 릴리스 이미지와 서명 ConfigMap이 미러·적용됨 | 다이제스트로 명시해 업데이트한다 |

업데이트 서비스 없이 진행할 때(변경, 승인 필요):

1. 연결된 호스트에서 다이제스트 확인:
   `oc adm release info -o 'jsonpath={.digest}{"\n"}' quay.io/openshift-release-dev/ocp-release:<4.y.z>-<아키텍처>`
2. 미러된 릴리스 서명 ConfigMap이 클러스터에 적용됐는지 확인한다. oc-mirror v2는 `working-dir/cluster-resources/signature-configmap.json`을 만든다. 파일의 `metadata.namespace`는 고치지 않는다. 네임스페이스 값은 문서에서 찾지 못했으므로(미확인) 생성된 파일을 기준으로 한다.
3. `oc adm upgrade --allow-explicit-upgrade --to-image <미러 레지스트리>/<저장소>@<다이제스트>`

태그 대신 다이제스트를 쓴다. 다이제스트는 반입 전 연결된 호스트에서 얻은 값과 미러 레지스트리의 값을 대조한다.

## 6. 결과에 남길 것

- 현재·목표 버전, 정한 경로와 근거(어느 출력이나 문서인지)
- 막는 조건과 해소 순서
- Operator 호환성 표
- 미러 범위 변경이 필요한지
- 미확인 항목과 확인 방법

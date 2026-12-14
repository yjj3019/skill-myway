# 폐쇄망 미러링(oc-mirror v2)

확인 기준: OpenShift Container Platform 4.19 문서 "Disconnected environments"의 oc-mirror v2 장. 명령에는 `--v2`를 붙인다. 다른 버전은 해당 문서로 다시 확인한다.

## 1. 흐름 고르기

| 흐름 | 쓰는 때 | 명령 형태 |
|---|---|---|
| 미러→디스크(m2d) | 연결된 호스트에서 반입용 파일을 만든다 | `oc mirror -c <isc.yaml> file://<작업폴더> --v2` |
| 디스크→미러(d2m) | 반입한 파일을 폐쇄망 레지스트리에 올린다 | `oc mirror -c <isc.yaml> --from file://<작업폴더> docker://<레지스트리> --v2` |
| 미러→미러(m2m) | 한 호스트가 양쪽에 닿는다 | `oc mirror -c <isc.yaml> --workspace file://<작업폴더> docker://<레지스트리> --v2` |

- d2m과 m2m은 레지스트리를 바꾸는 변경이다. 승인 뒤에 실행한다.
- 실행 전에 같은 인자에 `--dry-run`을 붙여 본다. 결과는 `working-dir/dry-run/`의 `mapping.txt`(미러할 목록)와 `missing.txt`(빠진 목록)다.
- 반입 파일은 `archiveSize`(GiB)로 나뉜 tar 묶음이다. 파일 이름 형식(`mirror_000001.tar` 등)은 OCP 4.19 문서 본문에서 확인하지 못했다(미확인). 실제 출력 파일을 기준으로 반입 목록을 만든다.

## 2. ImageSetConfiguration 점검표

```yaml
kind: ImageSetConfiguration
apiVersion: mirror.openshift.io/v2alpha1
archiveSize: 4
mirror:
  platform:
    channels:
    - name: stable-4.y
      minVersion: 4.y.a
      maxVersion: 4.y.b
    graph: true
  operators:
  - catalog: registry.redhat.io/redhat/redhat-operator-index:v4.y
    packages:
    - name: example-operator
      channels:
      - name: stable
  additionalImages:
  - name: registry.example.com/tools/example-image:1.0
```

위 값은 모두 가상 예시다.

| 확인 | 기준 |
|---|---|
| 플랫폼 채널 | 현재 버전, 중간 경유 버전, 목표 버전이 모두 `minVersion`~`maxVersion` 안에 든다. 마이너를 넘으면 각 마이너 채널을 모두 넣는다 |
| `graph: true` | 클러스터 안 업데이트 서비스(OSUS)를 쓸 때 업데이트 그래프 데이터를 함께 미러한다 |
| Operator 카탈로그 | 카탈로그 태그가 목표 OpenShift 마이너와 맞다. 업데이트 중이면 현재·목표 카탈로그가 둘 다 필요한지 판단한다 |
| 패키지·채널 | 설치된 Operator의 패키지 이름과 구독 채널이 들어 있다. 패키지만 적고 채널을 빼면 범위가 넓어질 수 있으니 결과의 `mapping.txt`로 확인한다 |
| `additionalImages` | 레지스트리 호스트를 포함한 전체 이름으로 적는다 |
| 비밀 정보 | 설정 파일에 풀 시크릿이나 레지스트리 계정을 넣지 않는다 |

## 3. 반입 뒤 클러스터에 적용

d2m이나 m2m이 끝나면 `<작업폴더>/working-dir/cluster-resources/`에 클러스터 자원이 생긴다.

- ImageDigestMirrorSet(IDMS), ImageTagMirrorSet(ITMS): 이미지 출처를 미러로 돌린다
- CatalogSource 또는 ClusterCatalog: 미러된 Operator 카탈로그
- UpdateService: `graph: true`로 그래프를 미러했을 때
- 릴리스 서명 ConfigMap: 릴리스 이미지를 미러했을 때만

적용은 `oc apply -f <파일>`이다(변경, 승인 필요). IDMS·ITMS 적용은 노드 설정을 바꿔 노드가 차례로 갱신될 수 있다. 적용 전에 이 영향을 사용자에게 알리고, 적용 뒤 MachineConfigPool 상태를 확인하는 단계를 붙인다. 노드 재부팅 여부는 버전 문서로 확인하고 짐작하지 않는다.

## 4. 오류 확인

- 실행 오류는 `<작업폴더>/working-dir/logs/`의 `mirroring_error_<날짜_시각>.log` 형태 파일에 남는다.
- 빠진 이미지는 `--dry-run`의 `missing.txt`와 대조한다.
- 같은 명령을 다시 돌리기 전에 실패한 이미지 목록과 원인(인증, 디스크, 네트워크)을 먼저 적는다.

## 5. 미러 삭제

삭제는 되돌릴 수 없다. 두 단계로 나눠 첫 단계 결과를 사용자와 확인한다.

1. 삭제 목록 만들기(레지스트리를 바꾸지 않는다):
   `oc-mirror delete --config <delete-isc.yaml> --workspace file://<작업폴더> --v2 --generate docker://<레지스트리>`
   설정 파일의 `kind`는 `DeleteImageSetConfiguration`이다.
2. 승인 뒤 삭제:
   `oc-mirror delete --v2 --delete-yaml-file <작업폴더>/working-dir/delete/delete-images.yaml docker://<레지스트리>`

이 명령은 매니페스트만 지운다. 저장 공간을 되찾으려면 레지스트리 쪽 가비지 컬렉션이 따로 필요하다. 레지스트리 제품마다 방법이 다르므로 그 제품 문서를 따른다.

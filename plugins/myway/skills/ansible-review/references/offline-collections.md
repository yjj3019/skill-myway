# 폐쇄망 컬렉션·실행 환경 준비

확인 기준: docs.ansible.com의 `ansible-galaxy` 명령 문서, Red Hat Ansible Automation Platform 2.5 문서(ansible-builder, 사설 자동화 허브). 쓰는 버전 문서로 다시 확인한다.

## 1. 요구사항 파일

```yaml
# collections/requirements.yml
collections:
  - name: example_ns.example_collection
    version: "1.2.3"
```

버전을 고정한다. 범위로 두면 반입할 때마다 다른 버전이 들어올 수 있다.

## 2. 연결된 호스트에서 내려받기

```
ansible-galaxy collection download -r collections/requirements.yml -p ./collections-offline
```

컬렉션과 의존 컬렉션을 tar 묶음으로 받는다. 받은 폴더 전체를 반입한다. 반입 전에 묶음 목록과 체크섬을 남겨 반입 뒤 대조한다.

## 3. 폐쇄망에서 설치

`download`는 받은 폴더에 `requirements.yml`도 만든다. 폴더 전체를 옮긴 뒤 그 폴더에서 이 파일로 설치하는 방법이 문서에 나온 경로다. 설치 위치를 정하려면 `-p`를 붙인다.

```
cd collections-offline
ansible-galaxy collection install -r requirements.yml -p ../collections
```

`--offline`은 배포 서버에 연결하지 않고 tar 묶음을 설치하는 옵션이다. 1절처럼 이름과 버전으로 적은 요구사항 파일에 `--offline`을 함께 쓰는 조합은 문서에서 찾지 못했다(미확인).

직접 만든 요구사항 파일에서 묶음을 가리키려면 `type: file`을 쓴다. 상대 경로는 요구사항 파일 위치가 아니라 현재 작업 폴더 기준이다.

```yaml
collections:
  - name: ./example_ns-example_collection-1.2.3.tar.gz
    type: file
```

묶음 하나를 직접 설치할 때는 `ansible-galaxy collection install ./example_ns-example_collection-1.2.3.tar.gz -p ./collections`처럼 파일 경로를 준다.

## 4. 사설 자동화 허브

Automation Platform을 쓰면 반입한 컬렉션을 사설 자동화 허브에 올려 여러 실행 환경이 같은 출처를 쓰게 한다. 허브에 올리는 작업은 공유 시스템 변경이므로 승인 뒤에 한다.

## 5. 실행 환경 이미지

- `ansible-builder`로 컬렉션과 파이썬·시스템 의존성을 담은 실행 환경 이미지를 만든다. 폐쇄망 빌드는 정의 파일 `version: 3`에서 기본 이미지를 사설 허브(또는 사설 레지스트리)에서 가져오게 한다.
- 빌드는 연결된 호스트에서 하고 이미지를 반입하는 방법도 있다. 어느 쪽이든 이미지 다이제스트를 기록한다.
- 반입한 실행 환경으로 돌릴 때는 `ansible-navigator run site.yml --eei <이미지> --pp never -m stdout`처럼 이미지를 지정하고 내려받기를 끈다. `--pp`의 기본값 `tag`는 태그가 `latest`면 항상 내려받으려 한다. 이 명령은 문서의 옵션 설명으로 조합했고 실행해 보지 않았다.

## 6. 반입 점검

| 확인 | 기준 |
|---|---|
| 버전 | 요구사항 파일의 버전과 반입 묶음의 버전이 같다 |
| 의존성 | `download`가 받은 의존 컬렉션이 함께 반입됐다 |
| 무결성 | 반입 전후 체크섬이 같다 |
| 파이썬 의존성 | 컬렉션이 요구하는 파이썬 패키지가 실행 환경에 있다 |

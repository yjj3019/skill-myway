# 플레이북·롤 점검표

확인 기준: docs.ansible.com의 Ansible 문서(check mode, logging, ansible-lint 프로필)와 ansible.builtin 모듈 문서. 쓰는 ansible-core·컬렉션 버전 문서로 다시 확인한다.

## 1. FQCN

```yaml
# 고치기 전
- name: 설정 파일 복사
  copy:
    src: app.conf
    dest: /etc/example/app.conf

# 고친 뒤
- name: 설정 파일 복사
  ansible.builtin.copy:
    src: app.conf
    dest: /etc/example/app.conf
    mode: "0644"
```

짧은 이름은 설치된 컬렉션에 따라 다른 모듈로 풀릴 수 있다. 파일 권한(`mode`)은 따옴표로 감싼 문자열로 적어 8진수 해석 실수를 막는다.

## 2. 멱등성

```yaml
# 고치기 전: 매번 changed로 보고한다
- name: 앱 초기화
  ansible.builtin.command: /opt/example/bin/init

# 고친 뒤: 결과 파일이 있으면 건너뛴다
- name: 앱 초기화
  ansible.builtin.command: /opt/example/bin/init
  args:
    creates: /opt/example/.initialized
```

- 조회만 하는 명령은 `changed_when: false`로 둔다.
- 출력으로 변경 여부를 판단할 수 있으면 `changed_when: "'변경 문구' in result.stdout"`처럼 조건을 둔다. 조건 문구는 실제 출력으로 확인한다.
- 같은 플레이북을 두 번 돌렸을 때 두 번째 실행의 changed가 0인지 본다. 확인하지 못했으면 미확인으로 적는다. 롤 시험에 Molecule을 쓰면 converge를 두 번 돌려 changed=0을 확인한다.

## 3. 권한 상승

- 플레이 전체 `become: true`보다 필요한 작업·블록에만 둔다.
- `become_user`를 바꾸면 그 계정의 권한과 파일 소유권을 함께 확인한다.

## 4. 비밀

```yaml
- name: 서비스 계정 비밀번호 설정
  ansible.builtin.user:
    name: example_user
    password: "{{ example_user_password_hash }}"
  no_log: true
```

- 값은 vault로 암호화한 변수 파일이나 실행 플랫폼의 자격증명에서 가져온다(`ansible-vault create`, 실행 시 `--ask-vault-pass` 또는 암호 파일).
- `no_log`는 로그에 값을 남기지 않게 하지만 디버깅 출력에는 영향이 없다. 비밀을 다루는 작업에서 `debug`로 변수를 찍지 않는다.
- 값 하나만 암호화할 때는 입력을 받는 방식을 쓴다. `ansible-vault encrypt_string --vault-id <label>@<암호 파일> --stdin-name '<변수명>'`을 실행해 값을 넣고 Enter 없이 Ctrl-D를 누른다. 값을 명령줄에 직접 적으면 셸 이력에 남는다.

## 5. 실패 처리

```yaml
- name: 설정 검증과 되돌리기
  block:
    - name: 설정 적용
      ansible.builtin.template:
        src: app.conf.j2
        dest: /etc/example/app.conf
        validate: /opt/example/bin/check-config %s
  rescue:
    - name: 실패를 알리고 중단
      ansible.builtin.fail:
        msg: "설정 검증 실패, 기존 파일을 유지했다"
```

- `ignore_errors: true`는 실패를 숨긴다. 남긴다면 이유를 주석으로 적고 뒤에서 결과를 확인한다.
- `validate`를 지원하는 모듈은 적용 전에 설정을 검사하게 한다.

## 6. 대상 범위와 변수

- `hosts:`는 인벤토리 그룹 이름으로 쓴다. 실행할 때 `--limit`으로 좁힐 수 있게 한다.
- 롤 변수에는 롤 이름 접두사를 붙인다(`example_app_port`).
- 변수 우선순위가 헷갈리는 곳(같은 이름이 `defaults/`와 `group_vars/`에 다 있는 경우)은 결과에 적는다.

## 7. 핸들러와 태그

- 서비스 재시작은 `notify`와 핸들러로 하고, 설정이 바뀔 때만 돌게 한다.
- 태그는 부분 실행에 쓴다. 태그로 나눠 돌릴 때 앞 단계 결과에 기대는 작업이 빠지지 않는지 본다.

## 8. ansible-lint 프로필

프로필은 느슨한 것부터 `min`, `basic`, `moderate`, `safety`, `shared`, `production` 순이다. 어느 프로필로 돌렸는지와 버전을 결과에 적는다. 명령줄에서는 `--profile <이름>`으로 고르고, 폐쇄망에서는 `--offline`을 붙여 요구사항 설치와 스키마 갱신을 끈다. 쓰는 버전의 도움말로 다시 확인한다.

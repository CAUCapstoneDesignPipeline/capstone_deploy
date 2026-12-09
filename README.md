# capstone_deploy

CAPSNOTE 운영 배포 저장소입니다. BE·FE·AI 세 저장소가 여기 있는 워크플로 하나를 불러 운영에 배포합니다.

GCP는 이 저장소 `main`의 `.github/workflows/release.yml`만 운영 권한을 얻도록 묶여 있습니다. 그래서 `main`에 병합하는 순간 다음 배포부터 바뀐 도구가 쓰입니다. 변경은 PR로만 넣습니다.

## 배포하는 법

각 제품 저장소에서 합니다.

| 하려는 일 | 방법 |
|---|---|
| 새 버전 배포 | GitHub Release를 게시한다. 태그는 `v`로 시작하고 배포 브랜치(BE·FE `main`, AI `develop`)에 있는 커밋이어야 한다 |
| 되돌리기 | Actions → Release → Run workflow → `rollback` |
| 설정 변경 | 이 저장소의 `config/app.json`이나 `config/ai.json`을 PR로 고친 뒤, BE(앱 설정)나 AI(AI 설정) 저장소에서 `config`로 실행 |
| BE의 AI profile 변경 | `config/app.json`의 `ai.profiles`를 PR로 고친 뒤, AI 저장소에서 `config`를 먼저 실행하고(새 profile을 attestation에 넣는다) BE 저장소에서 `config`를 실행 |
| 검토한 manifest 그대로 배포 | `deploy/gcp/releases/<id>.json`을 PR로 넣은 뒤 BE에서 `manifest`로 실행 |

릴리즈는 현재 운영 상태에서 이미지만 바꿔 올립니다. 운영 상태의 기준은 GCS의 `state.json`입니다.

배포가 멈추면 호출한 저장소에 `[CD] <구성요소> 배포가 멈춤` 이슈가 열립니다. 저절로 멈추는 경우는 이렇습니다.

- BE가 이미 적용된 Flyway 파일을 고치거나 지웠다. 덧붙이기만 한 경우는 백업을 뜨고 자동으로 올린다.
- AI 응답 스키마가 운영 중인 BE의 `schemas.json`과 맞지 않는다.
- AI의 개념 추출 코드가 바뀌어 고정된 IDF를 다시 만들어야 한다.

## 구성

| 경로 | 내용 |
|---|---|
| `.github/workflows/release.yml` | 이미지 게시, 앱 배포, AI 배포(넓히기 → 교체 → 좁히기), 실패 알림 |
| `deploy/gcp/` | 배포 도구와 앱 호스트 도구. `caller.py`가 호출자 검증, `auto.py`가 앱, `ai_auto.py`가 AI |
| `config/` | 이미지가 아닌 운영 설정. secret 버전, AI provider와 프로필, 동시 처리 수 |
| `infra/gcp/` | terraform. 권한 조건은 `production/iam.tf` |

AI 호스트 도구(`/opt/capstone-ai`)는 AI 저장소 `deploy/gcp/`에 있고 배포가 갱신하지 않습니다.

## 고칠 때

```bash
python3 -m unittest discover -s deploy/gcp/tests
```

```bash
python3 deploy/checks/workflows.py
```

terraform은 `infra/gcp/production`에서 `terraform test`로 정책 시험을 돌립니다. 권한 조건(`iam.tf`)을 바꾸면 적용 전에 진행 중인 배포가 없는지 확인합니다.

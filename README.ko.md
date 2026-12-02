# next-on-workers

[English](README.md) · 한국어

Next.js + Tailwind CSS 앱을 Cloudflare Workers에 올리고, 라이브 주소가 이 빌드를 서빙하는지 증명합니다. OpenNext 어댑터로 Next.js를 배포하는 코딩 에이전트가 쓰는 스킬입니다. 이런 배포에서는 `next dev`가 통과하고 CLI가 버전 ID를 찍습니다. 그런데도 라이브 페이지가 깨져 있거나, 스타일이 없거나, 공개되면 안 되는데 공개돼 있기 쉽습니다.

- **아무도 고르지 않은 자원은 없습니다.** 에이전트는 Wrangler 설정을 틀에서 손수 씁니다. `migrate`는 그것이 만드는 R2 버킷에 동의한 뒤에만 돌리고, 더한 바인딩을 하나씩 검토합니다.
- **계정을 확인합니다.** 무엇이든 쓰기 전에 설정의 `account_id`와 `wrangler whoami`가 같아야 합니다.
- **캐시를 페이지에 맞춥니다.** 다시 만드는 페이지가 없으면 정적 자산 캐시를 씁니다. Cache Components를 켜고 캐시가 없으면 workerd에서 모든 페이지가 멈췄습니다. 스킬은 그 상태로 내보내지 않습니다.
- **비밀 값은 묶음 밖에 둡니다.** 로컬 빌드는 `.env*` 값을 Worker 안에 복사합니다. 사전 점검 스크립트가 묶인 키를 보여 주고, 비밀처럼 보이는 키에는 실패를 냅니다.
- **먼저 workerd에서 미리 봅니다.** `opennextjs-cloudflare preview`로 경로 종류마다 하나씩 확인하고, 드라이런 크기를 요금제 한도와 비교합니다.
- **볼 사람은 사용자가 정합니다.** 공개, 사용자 도메인, Cloudflare Access 중 하나를 고를 때까지 `workers.dev`와 미리보기 주소를 꺼 둡니다.
- **라이브는 이 빌드라는 뜻입니다.** 라이브 확인은 빌드 ID, 페이지가 쓰는 Tailwind 클래스, 동적 부분만 그리는 문구를 맞춰 봅니다. 상태 코드 하나로는 인정하지 않습니다.

## 생김새

```
대상 고정: 계정, Worker 이름, 볼 사람, 캐시 필요
→ 준비: create-next-app --tailwind + 틀에서 붙인 어댑터
→ workerd에서 돌게 하기: 캐시, env 파일, preflight.py
→ workerd 미리보기: 127.0.0.1에 check_live.py, 드라이런 크기
→ 볼 사람 정하기: workers.dev / 사용자 도메인 / Access
→ 깨끗한 커밋 하나 배포, 버전 ID 기록
→ 라이브 증명: 공개 주소에 check_live.py + deployments status
→ README에 기록하고 읽어 주기
```

| 참고 문서 | 정하는 것 |
|---|---|
| [setup.md](skills/next-on-workers/references/setup.md) | 새 앱과 기존 앱, Tailwind v4 연결, 손으로 붙이기, `migrate`가 쓰는 것과 줄마다 정할 것, 정적 내보내기 |
| [runtime.md](skills/next-on-workers/references/runtime.md) | 캐시 표, 캐시 가로채기, env 값이 들어가는 곳, proxy, DB 클라이언트, 메모리, 크기, 이미지 |
| [exposure.md](skills/next-on-workers/references/exposure.md) | Wrangler의 공개 기본값, 사용자 도메인, Access, 밖에서 확인하기 |
| [deploy.md](skills/next-on-workers/references/deploy.md) | 배포 전 조건, deploy와 upload, 배포 메시지, 버전 확인, 되돌리기, README 기록 틀 |
| [sources.md](skills/next-on-workers/references/sources.md) | 실제로 일어난 일에서 나온 규칙, 미리 정한 규칙, 읽은 문서 |

스크립트는 두 개입니다. 표준 라이브러리 Python만 쓰고, 사용자가 준 주소에 보내는 GET 말고는 네트워크를 쓰지 않습니다.

- [preflight.py](skills/next-on-workers/scripts/preflight.py)는 프로젝트를 읽고 FAIL, WARN, INFO 줄을 냅니다. 대상은 설정, 바인딩, 공개 기본값, 캐시 연결, Tailwind 연결, Worker에 묶인 `.env*` 키, 드라이런 크기입니다.
- [check_live.py](skills/next-on-workers/scripts/check_live.py)는 미리보기나 라이브 주소를 확인합니다. 페이지 상태, 기대 문구, 연결된 CSS와 Tailwind 클래스, `/BUILD_ID`의 빌드 ID, 진짜 404, 추가 경로를 봅니다. 로그인 뒤 앱은 `--private --signin-host <host>`로 확인합니다.

틀은 [wrangler.jsonc](skills/next-on-workers/assets/wrangler.jsonc)와 [open-next.config.ts](skills/next-on-workers/assets/open-next.config.ts)입니다. 스킬의 한국어 본문은 [SKILL.ko.md](skills/next-on-workers/SKILL.ko.md)와 [sources.ko.md](skills/next-on-workers/references/sources.ko.md)에 있습니다. 에이전트는 영어 `SKILL.md`만 읽습니다.

## 설치

Claude Code:

```
/plugin marketplace add robfold/next-on-workers
/plugin install next-on-workers@next-on-workers
```

다른 에이전트는 [skills CLI](https://skills.sh)로 설치합니다.

```
npx skills add robfold/next-on-workers
```

또는 [`skills/next-on-workers/`](skills/next-on-workers/)를 에이전트의 스킬 폴더에 복사합니다. Claude Code는 `~/.claude/skills/`입니다.

## 쓰는 법

에이전트에게 "이 Next.js 앱 Cloudflare Workers에 올려", "OpenNext로 배포해", "로컬은 되는데 워커에서 깨져"라고 말하거나 직접 부릅니다.

```text
$next-on-workers 이 Next.js + Tailwind 앱을 app.example.com으로 Cloudflare Workers에 올려 줘. 다시 만드는 페이지는 없어. 라이브 페이지가 이 빌드인지 증명해 줘.
```

스킬은 이렇게 움직입니다.

1. 계정, Worker 이름, 볼 사람, 다시 만드는 페이지가 있는지 묻고, CLI 계정을 확인합니다.
2. 틀로 어댑터를 붙이거나, `migrate`가 쓴 것을 검토합니다.
3. 캐시를 고르고, 비밀 값을 `.env*` 파일에서 옮기고, 사전 점검 스크립트를 돌립니다.
4. workerd에서 빌드하고 미리 보며, 경로 종류마다 확인하고, 업로드 크기를 잽니다.
5. 볼 사람을 고를 때까지 앱을 닫아 둡니다.
6. 사용자가 허락하면 깨끗한 커밋 하나를 배포하고 버전 ID를 기록합니다.
7. 공개 주소에서 빌드 ID, Tailwind 클래스, 동적 문구를 확인하고, 새 버전이 트래픽을 모두 받는지 확인합니다.
8. README에 배포 기록을 쓰고, 확인하지 못한 것과 함께 읽어 줍니다.

## 시험

```sh
python3 -m unittest discover -s tests
```

## 출처

규칙의 바탕은 OpenNext로 Workers에 올린 Next.js 앱들과 시험 앱입니다. 시험 앱은 Next.js 16.4.6, `@opennextjs/cloudflare` 1.20.19, Wrangler 4.169.1에서 주장마다 확인했습니다. 대조한 문서는 OpenNext, Cloudflare Workers, Next.js 문서입니다. [sources.ko.md](skills/next-on-workers/references/sources.ko.md)에 일어난 일, 미리 정한 것, 돌려 보지 않은 것을 적었습니다.

## 라이선스

[MIT](LICENSE)

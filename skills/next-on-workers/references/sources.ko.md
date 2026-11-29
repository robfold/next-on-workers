# 출처

## 실제 작업

규칙의 바탕은 두 가지다. 하나는 2026-11-14부터 2026-11-29까지 OpenNext로 Cloudflare Workers에 올린 Next.js 앱들이다. 다른 하나는 2026-11-29에 주장마다 현재 판에서 다시 확인하려고 만든 시험 앱이다. 판은 Next.js 16.4.6, `@opennextjs/cloudflare` 1.20.19, Wrangler 4.169.1, Tailwind CSS 4.3.3이다. 시험 앱 결과는 로컬 workerd 미리보기에서 나왔다. 배포한 Worker에서 나온 결과가 아니다.

규칙 11개는 실제로 일어난 일에서 나왔다.

| 규칙 | 일어난 일 |
|---|---|
| 허락 없이 새 자원을 만들지 않는다. 계정은 확인한다 (1단계, [setup.md](setup.md#what-migrate-writes)) | 시험 앱에서 `opennextjs-cloudflare migrate`를 돌렸다. 그러자 CLI에 마침 로그인된 계정에 R2 버킷 `app-opennext-cache`가 생겼다. 이 작업의 계정이 아니었다. 출력은 버킷을 말하지 않았고, 나중에 `wrangler r2 bucket list`로 보고서야 알았다. |
| Cache Components에는 증분 캐시가 필요하다 ([runtime.md](runtime.md#cache)) | 2026-11-15에 어댑터 1.20.17 앱에서 workerd 요청이 모두 멈췄다. 출시하려고 Cache Components를 껐다. 2026-11-29 시험 앱에서 다시 났다. Cache Components를 켜고 증분 캐시가 없으면 모든 페이지가 500을 냈다. 로그는 "Worker's code had hung"이었다. 정적 자산 캐시와 R2 캐시는 둘 다 200을 냈다. Cache Components를 끄고 캐시가 없어도 200이었다. |
| 상태 코드는 라이브 확인이 아니다. 캐시 가로채기는 끈다 ([runtime.md](runtime.md#cache), [캐시 틀](../assets/open-next.config.ts)) | 정적 자산 캐시에 `enableCacheInterception: true`를 켰다. `<Suspense>` 동적 부분이 있는 페이지가 대체 화면만 담아 200을 냈다. 동적 부분은 끝내 그려지지 않았다. 가로채기를 끄자 요청마다 새로 그려졌다. |
| 비밀 값은 `.env*` 파일에 두지 않는다 ([runtime.md](runtime.md#environment-values)) | `.env.local`의 서버 전용 값이 `.open-next/cloudflare/next-env.mjs`에 들어갔다. 드라이런 `worker.js`에도 들어갔다. `.dev.vars`의 값은 들어가지 않았다. |
| `.dev.vars`는 로컬 전용이다 ([runtime.md](runtime.md#environment-values)) | 2026-11-17에 한 앱이 로컬 로그인 우회 스위치를 `.dev.vars`에 두었다. OpenNext 배포 로그에 "Using secrets defined in .dev.vars"가 찍혔다. 확인해 보니 운영 시크릿 목록은 비어 있었다. 스위치는 로컬 실행용 명령 인자로 옮겼다. |
| 배포 메시지에 띄어쓰기를 넣지 않는다 ([deploy.md](deploy.md)) | 2026-11-15에 Wrangler 4.162로 OpenNext 프로젝트에 `wrangler deploy --message "… v0.1.0"`을 돌렸다. Wrangler는 이 배포를 `opennextjs-cloudflare deploy`로 넘겼다. 그때 메시지가 띄어쓰기에서 갈라졌고, entry-point 오류로 배포가 실패했다. |
| 배너가 아니라 실제로 쓰는 Tailwind 클래스를 확인한다 (7단계, [check_live.py](../scripts/check_live.py)) | 압축한 CSS에 `tailwindcss` 라이선스 주석이 남지 않았다. Tailwind가 돌았다는 믿을 만한 표시는 페이지가 쓰는 클래스뿐이다. 예: `.bg-zinc-50{`. |
| 큰 업로드는 Next.js 밖에서 흘려보낸다 ([runtime.md](runtime.md#other-differences-from-nodejs)) | 영상 업로드를 받는 앱이 업로드를 Next.js 서버 코드에서 직접 만든 Worker 진입점으로 옮겼다. 서버 코드가 요청 본문 전체를 Worker의 128 MB 안에 올렸기 때문이다. 새 진입점은 R2로 흘려보낸다. |
| `create-next-app`이 쓴 것을 검토한다 ([setup.md](setup.md#new-app)) | `create-next-app` 16.4.6은 `cacheComponents`와 `partialPrefetching`을 켰다. Tailwind는 PostCSS 설정 없이 `@tailwindcss/turbopack` 로더로 연결했다. |
| 정적 내보내기에서는 Cache Components를 끈다 ([setup.md](setup.md#static-export-instead-of-opennext)) | `create-next-app` 기본 앱에 `output: "export"`를 넣었다. 기본값 `cacheComponents: true` 그대로였다. 그러자 `next build`가 "Invariant: PPR cannot be enabled in export mode"로 실패했다. 이 설정을 빼자 빌드됐다. 로컬 `wrangler dev`는 Tailwind 클래스, 404, 페이지 flight 데이터의 빌드 ID까지 맞게 서빙했다. |
| proxy는 미리보기에서 확인한다 ([runtime.md](runtime.md#other-differences-from-nodejs)) | 응답 헤더를 붙이는 `proxy.ts`가 어댑터 1.20.19 미리보기에서 돌았다. 그런데 Cloudflare 기능표는 여전히 Node.js 미들웨어를 "아직 지원 안 함"으로 적고 있었다. |

나머지는 이유를 밝히고 미리 정했다.

| 규칙 | 이유 |
|---|---|
| 첫 배포 전과 업그레이드마다 미리 본다 | 시험 앱에서 생성 파일과 런타임 동작이 Next.js, 어댑터, Wrangler 판에 따라 달라졌다. workerd에서 도는 로컬 실행은 미리보기뿐이다. |
| 사용자가 정하기 전까지 `workers_dev`와 `preview_urls`는 false | 키가 없으면 Wrangler가 둘 다 켠다. 그래서 첫 배포가 곧 공개가 된다. |
| 커밋 하나에 배포 하나 | 커밋과 짝을 이룬 버전은 알려진 상태로 되돌릴 수 있고 설명할 수 있다. |
| 쿠키 없이 밖에서 확인한다 | 로그인된 브라우저나 데워진 로컬 캐시는 남이 못 보는 페이지를 보여 줄 수 있다. |
| 사용자의 권한 규칙 안에서 배포한다 | 배포, DNS 레코드, Access 정책은 저장소 밖에 쓰는 일이다. 저마다 승인 절차가 있다. |

## 읽은 자료

이 스킬을 쓰려고 아래 자료를 읽었다. 시험 앱 결과와 문서가 다르면 스킬은 그 차이를 적고 미리보기에서 확인하라고 한다.

| 자료 | 읽은 절 | 이 스킬에서 쓰인 곳 |
|---|---|---|
| OpenNext Cloudflare 문서, [`opennextjs/docs`](https://github.com/opennextjs/docs) `pages/cloudflare`, 커밋 `a87a6dd` (2026-11-13) | Get Started. CLI(`build`, `populateCache`와 Access 도우미, `preview`, `deploy`, `upload`, `migrate`). Caching(지침, SSG 사이트, 정적 자산 캐싱, ISR 저장소 선택지). How-to: Environment variables, Develop and deploy, Image Optimization, Custom Worker. Troubleshooting. Known issues. | 캐시 선택과 그 자원 ([runtime.md](runtime.md#cache)), `migrate`가 쓰는 것 ([setup.md](setup.md#what-migrate-writes)), `--keep-vars`와 env 파일 ([runtime.md](runtime.md#environment-values)), `deploy`와 `upload` ([deploy.md](deploy.md)), Access 도우미 ([exposure.md](exposure.md#access-and-the-r2-cache)), 크기·모듈 해석 문제, 요청마다 만드는 DB 클라이언트 ([runtime.md](runtime.md#other-differences-from-nodejs)) |
| Cloudflare Workers 문서, developers.cloudflare.com (2026-11-29에 읽음) | Framework guides: Next.js(지원 기능, 기존 프로젝트 배포, 자동 설정). Platform limits(Worker 크기, 메모리). workers.dev 라우팅. Preview URLs. Custom Domains. Environments(로컬 개발의 시크릿). | 크기 한도와 드라이런, 128 MB 메모리 한도 ([runtime.md](runtime.md)), Wrangler 기본값과 볼 사람 선택 ([exposure.md](exposure.md)) |
| Next.js 16.4.6 문서 | `cacheComponents`, `partialPrefetching`, `runtime` 경로 구간 설정, 16 업그레이드(middleware에서 proxy로), Cache Components 이전 안내 | workerd의 Cache Components와 `proxy.ts` ([runtime.md](runtime.md)), `runtime = "edge"` 제거 ([setup.md](setup.md#existing-app)) |

이번 판에서 돌려 보지 않은 것: 미리보기 밖의 R2 재검증 설정, 실제 계정에서의 사용자 도메인·Access 경로, 시험 앱 자체의 배포.

## 함께 쓰는 스킬

- [flavored-stack](https://github.com/robfold/flavored-stack): 만들기 전에 스택을 고른다. 이 스킬은 그중 Next.js를 Workers에 올리는 길이다.
- [solo-agent-guards](https://github.com/robfold/solo-agent-guards): push와 배포가 정말 올라갔는지 증명한다.
- [make-it-fail](https://github.com/robfold/make-it-fail): Worker에서만 나는 실패가 첫 수정으로 안 풀릴 때 쓴다.
- [show-the-proof](https://github.com/robfold/show-the-proof): check_live 출력을 담은 PR 본문을 쓴다.

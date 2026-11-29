# Next on Workers (한국어)

에이전트가 읽는 정본은 [SKILL.md](SKILL.md)다. 이 파일은 같은 내용을 사람이 읽도록 옮긴 것이다.

Next.js + Tailwind CSS 앱을 OpenNext 어댑터(adapter, Next.js를 Worker 형식으로 바꾸는 도구)로 Cloudflare Workers에 올린다. 발행은 라이브 주소가 이 빌드를 서빙할 때만 인정한다. 페이지, 스타일, 배포한 빌드 ID가 모두 맞아야 한다.

이 스킬 없이 Next.js를 Workers에 올리면 세 가지로 실패한다.

- **`next dev`는 통과하고 Worker는 실패한다.** `next dev`는 Node.js에서 돌고, Worker는 workerd에서 돈다. workerd에서는 증분 캐시 없는 Cache Components 페이지가 멈춘다. 로컬 `.env` 값은 묶음 안에 들어간다.
- **설정 도구가 아무도 고르지 않은 것을 만들고 연다.** `opennextjs-cloudflare migrate`는 CLI에 로그인된 계정에 R2 버킷을 만들 수 있다. 요금이 붙을 수 있는 Images 바인딩도 넣는다. Wrangler는 공개 `workers.dev` 주소와 미리보기 주소를 기본으로 켠다.
- **"배포됨"이 "CLI가 버전 ID를 찍었다"는 뜻이 된다.** 주소는 여전히 옛 빌드나 스타일 없는 HTML, 500을 낼 수 있다. 200인데 동적 부분이 끝내 안 그려질 수도 있다.

## 단계

### 1. 대상을 고정한다

Cloudflare 계정, Worker 이름, 볼 사람을 묻는다. 볼 사람은 도메인 공개, `workers.dev` 공개, 로그인 뒤 중 하나다. 다시 만드는 페이지(ISR, `revalidateTag`, `revalidatePath`)가 있는지도 묻는다. `npx wrangler whoami`를 사용자가 말한 계정과 비교한다.

관문: 계정 ID, Worker 이름, 볼 사람, 캐시 필요가 적혀 있고, CLI 계정이 맞는다.

### 2. 프로젝트를 준비한다

[setup.md](references/setup.md)를 읽는다. `create-next-app --tailwind`로 시작하거나 기존 앱을 쓴다. 어댑터는 [설정 틀](assets/wrangler.jsonc)과 [캐시 틀](assets/open-next.config.ts)로 손수 붙인다. `migrate`는 그것이 만드는 버킷에 사용자가 동의할 때만 돌린다. 돌렸으면 쓴 줄을 모두 검토한다.

서버 코드가 없는 사이트는 [정적 내보내기](references/setup.md#static-export-instead-of-opennext)를 쓸 수 있다. 그때는 빌드, 미리보기, 배포 명령이 바뀐다.

관문: `account_id`가 든 Wrangler 설정이 있고, 그 안의 바인딩마다 사용자가 동의했다.

### 3. workerd에서 돌게 한다

[runtime.md](references/runtime.md)를 읽는다. 다시 만드는 페이지가 없으면 정적 자산 캐시를 쓰고 캐시 가로채기는 끈다. 서버 전용 비밀 값은 `.env*` 파일에서 Worker 시크릿으로 옮긴다. `python3 -I <this skill>/scripts/preflight.py .`을 돌린다.

관문: FAIL 줄이 없고, WARN 줄마다 사용자가 고쳤거나 받아들였다.

### 4. Workers 런타임에서 미리 본다

`npx opennextjs-cloudflare build` 뒤에 `npx opennextjs-cloudflare preview --port <빈 포트> --ip 127.0.0.1`을 돌린다. `python3 -I <this skill>/scripts/check_live.py http://127.0.0.1:<포트> --build-dir . --css-class <클래스> --expect-text "<동적 문구>"`를 돌린다. 앱에 있는 경로 종류마다 하나씩 `--path`로 더한다.

`npx wrangler deploy --dry-run --outdir .open-next/dry-run > .open-next/dry-run.log 2>&1`을 돌린다. 그다음 preflight를 `--dry-run-log .open-next/dry-run.log --plan <free|paid>`로 다시 돌린다. 빌드 뒤에는 Worker에 박힌 env 키도 보여 준다. 내가 띄운 서버만 끈다.

관문: check_live가 미리보기에서 0으로 끝나고, gzip 크기가 요금제 한도 안이다.

### 5. 볼 사람을 정한다

[exposure.md](references/exposure.md)를 읽는다. 사용자가 정하기 전까지 `workers_dev`와 `preview_urls`는 false로 둔다. 공개는 같은 계정 영역(zone)의 사용자 도메인이나 `workers.dev`다. 비공개는 공개 주소를 켜기 전에 Cloudflare Access를 앞에 세운다.

관문: 사용자가 볼 사람을 골랐고, 설정이 그 선택과 맞는다.

### 6. 커밋 하나를 배포한다

[deploy.md](references/deploy.md)를 읽는다. 이번 배포와 새 자원마다 사용자의 허락을 받는다. 커밋하고, 작업 트리가 깨끗한지 확인하고, 다시 빌드한다. 그다음 `npx opennextjs-cloudflare deploy`를 돌린다. 배포 메시지에는 띄어쓰기를 넣지 않는다. 예: `git:<sha>`.

관문: 출력에 버전 ID가 있고, 빌드는 깨끗한 트리에서 나왔다.

### 7. 라이브임을 증명한다

공개 주소 `https://<host>`에 4단계와 같은 옵션으로 check_live를 돌린다. 로그인 뒤 앱이면 `--private --signin-host <host>`를 쓴다. `npx wrangler deployments status`로 새 버전이 트래픽 100%를 받는지 확인한다. 브라우저로 페이지를 열어 눈으로 본다.

관문: 두 검사가 공개 주소에서 통과한다.

### 8. 기록하고 읽어 준다

라이브 주소, 버전 ID, 빌드 ID, 배포·되돌리기 명령, 겪은 함정을 프로젝트 README에 쓴다. 확인하지 못한 것과 함께 사용자에게 읽어 준다.

관문: README에 다시 배포하는 법과 되돌리는 법이 있다.

## 규모와 상관없이 지키는 규칙

- **첫 배포 전과 업그레이드마다 미리 본다.** 대상은 Next.js, 어댑터, Wrangler다.
- **허락 없이 새 자원을 만들지 않는다.** 버킷, 도메인, Images, Access 앱, DNS 레코드는 사용자 계정에 생기는 새 물건이다.
- **계정은 짐작하지 않고 확인한다.** 쓰기 명령 전에 `account_id`와 `wrangler whoami`가 같아야 한다.
- **비밀 값은 `.env*` 파일과 `vars`에 두지 않는다.** 로컬 빌드는 `.env*` 값을 Worker 안에 복사한다. `vars`는 평문이다. Worker 시크릿을 쓴다.
- **상태 코드는 라이브 확인이 아니다.** 빌드 ID, 실제로 쓰는 Tailwind 클래스, 동적 부분의 문구를 확인한다.
- **커밋 하나에 배포 하나.** 깨끗한 트리에서 배포해야 버전과 커밋이 짝을 이룬다.
- **사용자의 권한 규칙 안에서 배포한다.** 배포, DNS, Access는 저장소 밖에 쓰는 일이다.

## 출처

[sources.ko.md](references/sources.ko.md)가 규칙마다 출처를 밝힌다.

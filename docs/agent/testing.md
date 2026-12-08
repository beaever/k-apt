# 테스트와 검증

## 자동 테스트
- `backend/tests/test_parsing.py` — pytest 없이 그냥 실행한다. `test_`로 시작하는 함수를 모두 돌린다.
  - 고정 자료는 `tests/fixtures/`에 있다. K-apt 상세 HTML 2종과 표 안에 요건이 있는 HWP다.
  - 원문 팝업 경로는 `test_external_popup_routes`가 가짜 사이트(`page.route`)로 시험한다. K-apt에는 접속하지 않는다.
  - 새 원문 화면을 추가할 때는 이 테스트의 `pages`에 최소한의 HTML 구조를 더한다.
- `backend/tests/check_parse_pool.py` — 실제 수집과 같은 별도 프로세스(spawn)로 공고문 1건을 분석해 본다.
- `backend/tests/check_report_button.py` — 켜진 데스크톱 앱(`--remote-debugging-port`)에서 문제 보고 버튼을 눌러 다운로드 폴더에 zip이 저장되는지 확인한다. Playwright로 붙으면 다운로드 설정이 바뀌어 CDP로 클릭만 보낸다.
- CI
  - `windows-check.yml`: PR마다 돈다(문서만 바꾼 PR은 건너뜀). ZIP 실행 방식, 화면, 위 점검을 확인한다.
  - `desktop-build.yml`: `desktop/**`나 `frontend/**`가 바뀐 PR과 태그에서 돈다.
    설치 파일을 만들고, OCR 모델, 화면 HTML 날짜, 설치본의 문제 보고 버튼을 검사한다.
    PR에서는 설치 파일(NSIS) 없이 압축 안 한 앱(`--dir`)만 만들어 점검한다. 태그일 때만 설치 파일을 만들어 릴리스에 올린다.
  - 두 워크플로 모두 같은 PR에 연달아 푸시하면 앞 실행을 취소한다(`concurrency`). 푸시는 확인을 마친 뒤 한 번에 한다.

## 오프라인 검증 (먼저 이것부터)
- 개발 PC의 `backend/app/storage/cache-v1/`에 실제 공고 11건이 저장돼 있다. 이 중 3건이 스캔 PDF다.
  - 벤치마크와 비교에는 이 폴더를 스크래치 폴더로 **복사해서** 쓴다. 원본의 `.ocr.txt`를 지우거나 덮지 않는다.
  - 이 11건은 규칙을 다듬을 때 쓴 공고라 규칙에 유리하다. 새 규칙은 처음 보는 공고로도 확인한다.
- 화면은 빌드한 `frontend/out`을 `KAPT_FRONTEND_DIR`로 지정해 uvicorn으로 띄운다. 수집 요청은 `page.route`로 가짜 응답을 준다.

## 실제 K-apt 확인 (사용자 동의 후 최소한으로)
- 변경 하나당 1번, 한 지역, 짧은 기간으로 한다.
- 공고 하나만 볼 때는 상세 URL(`bidDetail.do?bidNum=...&type=3`)을 직접 연다. 세션만 먼저 확보한다(`establish_session`).
- 메인으로 돌려보내지거나 시간 초과가 반복되면 즉시 멈춘다.

## 성능 측정
- 같은 입력으로 설정을 **번갈아** 3번 이상 돌리고 중앙값을 쓴다. 다른 무거운 작업과 동시에 돌리지 않는다.
  - 2026-12-08에 다른 작업과 겹쳐 측정했더니 같은 설정이 2배씩 흔들렸다.
- 결과 값(엑셀 행)이 같은지도 함께 비교한다. 측정 스크립트와 원본 결과는 `docs/pr/<주제>/`에 남긴다. 예: `docs/pr/faster-ocr/`.

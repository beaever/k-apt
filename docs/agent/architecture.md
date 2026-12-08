# 구조와 수집 흐름

## 구성
- `backend/app/main.py` — FastAPI. `POST /api/collect`(작업 시작), `GET /api/collect/{id}`(진행·결과), `/download`(엑셀),
  `GET /api/report`(문제 보고 zip, `build_report`).
  - 수집 작업은 백그라운드 작업으로 돌고, 화면은 진행 상태를 주기적으로 조회한다.
  - 작업은 한 번에 하나만 받는다(429). 작업 정보는 메모리(`JOBS`)에 있다.
- `crawler/step1_search.py` — K-apt 목록. 메인 → 메뉴 링크 클릭 → 검색 → 쪽 넘기기.
- `crawler/step2_download.py` — 상세페이지·첨부 다운로드, 외부 대행사 원문 팝업 처리.
- `parser/step3_parse.py` — 텍스트 추출(PDF/HWP/HWPX/TXT, 스캔 PDF는 글자 인식)과 요건 추출.
- `export/step4_excel.py` — 화면용 행(`to_row_dict`)과 의뢰처 양식 엑셀(`build_excel`). 화면과 엑셀이 같은 변환을 쓴다.
- `frontend/app/page.tsx` — 단일 화면(검색 조건, 진행, 결과 표, 필터·정렬, 근거 보기).
- `desktop/` — Electron 설치 앱. `prepare.py`가 Python·브라우저·OCR 모델·화면을 resources/에 채운다.
- `launcher.py`, `start.bat`, `start.command` — ZIP 실행 방식(옛 방식). main 최신 커밋을 바로 받아 적용한다.

## 수집 흐름 (`run_collect`)
1. 검색어를 `search_terms`로 나눈다("아스콘·아스팔트" → 두 번 검색). 검색어마다 목록 페이지를 새로 연다.
2. 목록을 쪽마다 읽고 공고번호로 중복을 없앤다. 목록 검색·쪽 이동·세션 확보는 `_retry`(3회, 3초/10초)로 감싼다.
3. 워커 `DETAIL_CONCURRENCY`(기본 5)개가 각자 브라우저 컨텍스트로 상세를 처리한다.
   - 저장본(`cache-v1/<공고번호>/detail.json`)이 있으면 K-apt에 접속하지 않는다.
   - 상세·K-apt 첨부는 HTTP 요청으로 받고, 외부 대행사 원문은 브라우저 팝업으로 받는다.
   - 다운로드는 `FETCH_ATTEMPTS`(3)번까지 다시 한다. 다시 해도 같은 결과인 실패는 `PERMANENT_ERRORS`에 둔다.
4. 분석은 별도 프로세스 풀(spawn)에서 한다. 스캔 PDF는 글자 인식 전용 풀(한 번에 1개)에서 다시 분석한다.
5. 접속 제한(`KaptAccessBlocked`)이 감지되면 즉시 전체를 멈춘다.

## 저장 위치
- 설치 앱: `%APPDATA%\KaptCollector\` — `backend.log`, `backend.prev.log`(직전 실행), `storage/`.
- `storage/<작업id>/result.xlsx`, `job.json`(작업 상태·행·조건, 문제 보고용) — 24시간 뒤 새 작업을 시작할 때 지운다.
- `storage/cache-v1/<공고번호>/` — 첨부파일, `detail.json`, `*.ocr.txt`(글자 인식 결과), `실패화면.html/png`. 30일 보관.
  - 추출 방식이 바뀌면 이름의 버전(cache-v1)을 올려 옛 저장본을 버린다.

## 환경변수
`KAPT_STORAGE_DIR`, `KAPT_FRONTEND_DIR`, `KAPT_LOG_DIR`(문제 보고에 넣을 기록 폴더), `KAPT_APP_VERSION`, `DETAIL_CONCURRENCY`, `PARSE_PROCESSES`, `OCR_ENABLED`, `CORS_ORIGINS`(기본 `http://localhost:3000`).

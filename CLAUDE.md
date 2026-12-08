# K-apt 낙찰 정보 수집기 — 에이전트 안내

K-apt 낙찰공고를 지역·공종·기간으로 검색하고, 공고문(HWP/HWPX/PDF, 스캔본은 글자 인식)에서
자본금·실적·공법번호를 뽑아 화면 표와 의뢰처 양식 엑셀로 만든다. 의뢰처는 Windows 설치 앱으로 쓴다.

## 꼭 지킬 것
- 답변·코드 설명·커밋 메시지는 한국어로 쓴다. 서비스 이름은 "K-apt 낙찰 정보 수집기"다(아스콘 전용이 아님).
- K-apt에 실제로 접속하는 일은 사용자 동의를 받고 최소한으로 한다. 반복 수집으로 차단된 적이 있다.
  확인은 저장된 공고와 테스트로 오프라인에서 먼저 한다. 차단 해제 버튼을 자동으로 누르거나 IP를 우회하지 않는다.
- 실패 건수보다 정확도가 우선이다. 확실하지 않은 값은 "확인 필요"로 남긴다.
- 질문에는 답만 한다. 코드는 사용자가 지시한 뒤에 바꾼다. 태그는 사용자가 명시적으로 요청할 때만 올린다.
- 모든 OS에서 동작해야 한다. 실제 사용 PC는 Windows다.
- 성능 개선을 주장할 때는 같은 조건에서 번갈아 여러 번 측정하고 중앙값을 쓴다. 한 번 잰 값으로 주장하지 않는다.

## 자주 쓰는 명령 (backend 폴더 기준)
- 테스트: `venv/bin/python tests/test_parsing.py` (Windows: `venv\Scripts\python.exe`)
- 분석 프로세스 점검: `venv/bin/python tests/check_parse_pool.py`
- 서버: `venv/bin/uvicorn app.main:app --port 8420`
- 설치 앱용 화면 빌드: frontend 폴더에서 `DESKTOP_BUILD=1 NEXT_PUBLIC_API_BASE= npm run build`

## 필요할 때 읽을 문서 (docs/agent/)
| 문서 | 이럴 때 읽는다 |
|---|---|
| [architecture.md](docs/agent/architecture.md) | 코드 구조, 수집 흐름, 동시 처리, 저장소 위치를 알아야 할 때 |
| [kapt-site.md](docs/agent/kapt-site.md) | K-apt·대행사(a2p, kg2b) 화면, 공고번호 형식, 다운로드 경로를 다룰 때 |
| [extraction-rules.md](docs/agent/extraction-rules.md) | 자본금·실적·공법 추출 규칙, 상태(정상/확인 필요/수집 실패), 엑셀 양식을 바꿀 때 |
| [client-decisions.md](docs/agent/client-decisions.md) | 의뢰처가 정한 규칙과 날짜. 규칙을 바꾸기 전에 반드시 확인 |
| [testing.md](docs/agent/testing.md) | 테스트 추가, 오프라인 검증, 실제 K-apt 확인, 성능 측정을 할 때 |
| [release.md](docs/agent/release.md) | PR 작성, 스크린샷 첨부, CI, 태그·설치 파일 배포를 할 때 |
| [troubleshooting.md](docs/agent/troubleshooting.md) | 의뢰처에서 오류·수집 실패가 났다는 연락을 받았을 때 |
| [history.md](docs/agent/history.md) | 지난 작업(PR별 변경과 근거)을 확인할 때 |

한 문서에 모든 내용을 넣지 않는다. 새 주제는 docs/agent/에 문서를 추가하고 위 표에 한 줄을 더한다.

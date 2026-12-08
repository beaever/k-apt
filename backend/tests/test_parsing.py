"""저장된 실제 K-apt 상세페이지 HTML로 파싱 로직 회귀를 방지하는 최소 self-check.

pytest 등 프레임워크 없이 단독 실행 가능: `python tests/test_parsing.py`
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import tempfile

from pydantic import ValidationError

from app.crawler.step2_download import _parse_detail_html, _unique_path
from app.export.step4_excel import to_row_dict
from app.parser import step3_parse
from app.parser.step3_parse import extract_text, parse_files, parse_requirements

FIXTURE_DIR = os.path.join(os.path.dirname(__file__), "fixtures")


def read_fixture(name: str) -> str:
    with open(os.path.join(FIXTURE_DIR, name), encoding="utf-8") as f:
        return f.read()


def test_a2p_layout_winner():
    """아파트장터(A2P) 형 상세페이지: '낙찰업체 정보' 표에서 회사명을 뽑는다."""
    html = read_fixture("detail_a2p.html")
    detail = _parse_detail_html(html)
    assert detail["winner"] == "주식회사 신광건설", detail
    assert detail["apt_name"] == "광교쌍용포레듀엔1단지", detail
    # K-apt에는 동수 421 / 세대수 7로 뒤바뀌어 등록된 공고 (a2p 원문 기준 세대수 421)
    assert detail["household_count"] == "421", detail


def test_household_count_validation():
    from app.crawler.step2_download import _household_count

    assert _household_count("33", "2328") == "2328"
    assert _household_count("700", "5") == "700"  # 뒤바뀐 값
    assert _household_count("0", "0") == ""  # 미등록 -> 확인 필요


def test_safe_filename_strips_path():
    from app.crawler.step2_download import _safe_filename

    assert _safe_filename("../../etc/공고문.hwp", "x") == "공고문.hwp"
    assert _safe_filename("..\\a\\b.pdf", "x") == "b.pdf"
    assert _safe_filename("", "123.bin") == "123.bin"


def test_kapt_native_layout_winner():
    """K-apt 자체 전자입찰 상세페이지: '참여업체 정보' 표의 successfulY 행에서 회사명을 뽑는다."""
    html = read_fixture("detail_kapt_native.html")
    detail = _parse_detail_html(html)
    assert detail["winner"] == "(주)두루빌엔지니어링", detail
    assert detail["household_count"] == "2328", detail


def test_requirement_line_extraction():
    text = (
        "5. 참가 자격\n"
        "다. 자본금 7억 이상인 업체\n"
        "마. 입찰공고일로부터 최근 5년간 공동주택 해당 면허 관련 공사 5건 이상인 업체\n"
        "다. 아스팔트 보수보강용 유무기 하이브리드 아스콘 코팅제를 이용한 보수공법(특허 제10-2222229호) 협약서 1부\n"
    )
    result = parse_requirements(text)
    assert "자본금 7억 이상" in result["capital"], result
    assert "5년간" in result["record"] and "5건 이상" in result["record"], result
    assert result["patent_no"] == "10-2222229", result


def test_requirement_needs_value_to_count_as_found():
    """키워드만 있고 값(금액/건수/특허번호)이 없는 줄은 "정상"으로 치지 않는다.
    값은 뒤쪽 줄에 있으면 계속 찾아서 쓰고, 끝내 없으면 found=False."""
    text = (
        "4) 자본금 증명서 1부\n"
        "사업실적 : 최근 5년간 공동주택 공사실적 5\n"
        "건 이상인 업체\n"
        "7) 공법 기술사용 협약서\n"
        "(특허 제10-2767595호, 해당 단지명 표기된 공고일 이후 발행분) 1부\n"
        "대표 전화 010-1234567\n"
    )
    result = parse_requirements(text)
    assert result["capital_found"] is False, result
    assert result["record_found"] and "5 건 이상" in result["record"], result
    assert result["patent_no"] == "10-2767595" and result["patent_no_found"], result


def test_absent_requirement_is_not_applicable_but_unextractable_file_is_not():
    """공고문에 관련 문구가 아예 없으면 "해당 없음"(정상), 텍스트를 못 뽑은 파일이 섞이면 단정하지 않는다."""
    with tempfile.TemporaryDirectory() as d:
        doc = os.path.join(d, "a.pdf")
        # 폭 없는 문자(U+2060)가 섞인 PDF 추출 텍스트도 금액으로 인식해야 한다
        text = "자본금 5\u2060억원 이상인 업체\n최근 5년간 공동주택 실적 5건 이상\n"
        import app.parser.step3_parse as p3

        orig = p3.extract_text
        p3.extract_text = lambda path, ocr=False: (text, None) if path == doc else ("", "스캔 PDF")
        try:
            r = p3.parse_files([doc])
            assert r["capital_found"] and "5억원" in r["capital"], r
            assert r["patent_no"] == p3.NOT_APPLICABLE and r["patent_no_found"], r
            # 공법번호는 의뢰처 요청으로 번호가 없으면 미적용. 읽지 못한 파일은 상태 칸 사유로 확인 필요가 된다.
            r = p3.parse_files([doc, os.path.join(d, "scan.pdf")])
            assert r["patent_no"] == p3.NOT_APPLICABLE and r["extract_errors"], r
            assert to_row_dict(r)["상태"].startswith("확인 필요"), to_row_dict(r)
            # 공법 이름만 있고 등록번호가 없어도 미적용
            text = "자본금 5억원 이상인 업체\n다. 공사 공법: 아크릴그라우팅 방수 공법\n"
            r = p3.parse_files([doc])
            assert r["patent_no"] == p3.NOT_APPLICABLE and r["patent_no_found"], r
            assert to_row_dict(r)["공법번호"] == "미적용", to_row_dict(r)
        finally:
            p3.extract_text = orig


def test_disciplinary_notice_is_not_a_record_requirement():
    """"최근 1년간 행정처분 확인서"만 있으면 실적 요건이 없는 공고다. 다른 "최근 N년간"은 단정하지 않는다."""
    assert parse_requirements("입찰공고일 전일 기준 최근 1년간\n행정처분 확인서 1부")["record_absent"]
    assert not parse_requirements("최근 3년간 시공 경험이 있는 업체")["record_absent"]


def test_household_from_notice():
    """공고문의 단지규모에서 세대수를 읽고, 실적 요건의 세대수는 무시한다."""
    cases = {
        "다. 단지규모 : 8개동 407세대": "407",
        "라. 단지규모 : 2 개동  103 세대": "103",
        "단지규모 : 2,646세대 28개동": "2646",
        "나. 연면적 및 규모 : 연면적 73,025.014㎡ / 세대수 588세대": "588",
        "최근 5년간 공동주택 500세대 이상 실적 5건": "",
        "세대수 500세대 이상 실적 5건": "",
    }
    for text, expected in cases.items():
        assert parse_requirements(text)["notice_household"] == expected, text


def test_kapt_household_wins_and_notice_value_is_marked():
    """K-apt 값을 우선하고, 공고문 값을 쓸 때만 출처를 근거로 남긴다."""
    base = {"bid_num": "1", "notice_household": "407", "notice_household_source": "공고문.hwp"}
    row = to_row_dict(base)
    assert row["세대수"] == "407" and "공고문.hwp" in row["_근거_세대수"]
    row = to_row_dict({**base, "household_count": "410"})
    assert row["세대수"] == "410" and "_근거_세대수" not in row


def test_ocr_reads_scan_but_row_still_needs_review():
    """스캔 PDF는 글자 인식으로 값을 채우되 정상으로 처리하지 않고, 값이 없어도 해당 없음으로 단정하지 않는다."""
    import pypdfium2

    original = step3_parse._ocr_pdf
    step3_parse._ocr_pdf = lambda path: "3공고일현재자본금5억이상인업체"
    try:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "scan.pdf")
            doc = pypdfium2.PdfDocument.new()
            doc.new_page(100, 100)
            doc.save(path)
            doc.close()
            assert parse_files([path])["extract_failed"], "OCR을 켜지 않으면 기존처럼 실패"
            parsed = parse_files([path], None, True)
    finally:
        step3_parse._ocr_pdf = original
    assert parsed["capital_found"] and parsed["ocr_used"]
    assert parsed["record"] == step3_parse.NOT_FOUND_REASON
    row = to_row_dict({"bid_num": "1", **parsed})
    assert row["자본금"] == "5억원(500,000,000원)" and "글자 인식" in row["상태"]


def test_ocr_stops_when_all_fields_found_and_limits_pages():
    """세 항목을 다 찾으면 다음 쪽을 읽지 않고, 못 찾아도 최대 쪽수까지만 읽는다."""
    import pypdfium2

    class Engine:
        def __init__(self, text):
            self.text, self.calls = text, 0

        def __call__(self, image):
            self.calls += 1
            return type("Result", (), {"txts": [self.text]})

    original = step3_parse._ocr_engine
    try:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "scan.pdf")
            doc = pypdfium2.PdfDocument.new()
            for _ in range(step3_parse.OCR_MAX_PAGES + 1):
                doc.new_page(100, 100)
            doc.save(path)
            doc.close()
            for text, expected in (
                ("자본금5억이상\n실적5건이상\n특허제10-1234567호", 1),
                ("내용없음", step3_parse.OCR_MAX_PAGES),
            ):
                engine = Engine(text)
                step3_parse._ocr_engine = lambda: engine
                step3_parse._ocr_pdf(path)
                assert engine.calls == expected, (text, engine.calls)
    finally:
        step3_parse._ocr_engine = original


def _pdf_with_text(path: str, text: str) -> None:
    """글꼴 하나로 된 최소 PDF. 스캔본 안의 숨은 글자처럼 짧은 텍스트를 넣는 데 쓴다."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    with open(path, "wb") as f:
        f.write(
            b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
            b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
            b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R"
            b"/Resources<</Font<</F1 5 0 R>>>>>>endobj\n"
            + f"4 0 obj<</Length {len(stream)}>>stream\n".encode() + stream + b"\nendstream endobj\n"
            b"5 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj\n"
            b"trailer<</Root 1 0 R>>\n%%EOF\n"
        )


def test_pdf_with_only_hidden_text_is_treated_as_scan():
    """숨은 글자 몇 자만 있는 PDF를 "요건 없음"으로 단정하지 않고 글자 인식 대상으로 넘긴다."""
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "scan.pdf")
        _pdf_with_text(path, "1234")
        parsed = parse_files([path])
    assert parsed["extract_failed"] and parsed["needs_ocr"]


def test_partly_scanned_notice_requests_ocr():
    """글자가 있는 첨부가 섞여 있어도 스캔 첨부가 있으면 글자 인식을 요청하고, 다른 오류로는 요청하지 않는다."""
    original = step3_parse.extract_text
    results = {"a.pdf": ("자본금 5억 이상", None), "b.pdf": ("", step3_parse.SCAN_PDF_ERROR), "c.hwp": ("", "HWP 파싱 실패")}
    step3_parse.extract_text = lambda path, ocr=False: results[path]
    try:
        assert parse_files(["a.pdf", "b.pdf"])["needs_ocr"]
        assert not parse_files(["a.pdf", "c.hwp"])["needs_ocr"]
    finally:
        step3_parse.extract_text = original


def test_scanned_forms_are_not_ocr_read():
    """서식 이름(동의서·신청서·입찰서 등)으로 끝나는 스캔본은 글자 인식을 하지 않고, 읽지 못한 파일로도 세지 않는다."""
    original = step3_parse.extract_text
    calls = []

    def fake(path, ocr=False):
        calls.append((path, ocr))
        return ("자본금 5억 이상", None) if ocr else ("", step3_parse.SCAN_PDF_ERROR)

    step3_parse.extract_text = fake
    try:
        parsed = parse_files(["입찰계획서.pdf", "개인정보_동의서.pdf", "입찰서_1.pdf", "입찰서 제출 안내.pdf"], None, True)
    finally:
        step3_parse.extract_text = original
    assert [p for p, ocr in calls if ocr] == ["입찰계획서.pdf", "입찰서 제출 안내.pdf"], calls
    assert parsed["capital_found"] and not parsed["extract_errors"], parsed


def test_method_requirement_without_method_word_needs_review():
    """공법·특허라는 말 없는 공법 요건을 "요건 없음"으로 단정하지 않고 근거 문장을 남긴다."""
    for line in ("바. 내구성과 접착성을 향상시키는 유화 아스팔트 시공 가능 업체", "마. 기술능력 : 개질 유화 아스팔트 조성물"):
        parsed = parse_requirements(line)
        assert not parsed["patent_no_absent"] and not parsed["patent_no_found"] and parsed["patent_no"] == line
    assert parse_requirements("나. 포장공사업 면허 보유 업체")["patent_no_absent"]


def test_redirect_to_main_is_reported_as_access_block():
    """목록 대신 메인으로 돌아오면 차단 안내를, 목록 페이지의 시간 초과는 원래 오류를 낸다."""
    import asyncio

    from playwright.async_api import TimeoutError as PlaywrightTimeoutError

    from app.crawler import step1_search

    class Navigation:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

    class Page:
        def __init__(self, url):
            self.url = url

        async def goto(self, *args, **kwargs):
            pass

        def expect_navigation(self, **kwargs):
            return Navigation()

        async def evaluate(self, *args):
            pass

        async def wait_for_function(self, *args):
            raise PlaywrightTimeoutError("timeout")

    for url, expected in (
        ("https://www.k-apt.go.kr/web/main/index.do", step1_search.KaptAccessBlocked),
        ("https://www.k-apt.go.kr/bid/bidList.do?type=3", PlaywrightTimeoutError),
    ):
        try:
            asyncio.run(step1_search.open_bid_result_page(Page(url)))
        except expected:
            continue
        raise AssertionError(url)


def test_detail_request_redirected_to_main_stops_collection():
    """수집 도중 제한되면 상세 대신 다른 페이지가 오므로 차단으로 보고, 정상 상세는 그대로 처리한다."""
    import asyncio

    from app.crawler import step1_search, step2_download

    class Response:
        ok = True

        def __init__(self, url, html):
            self.url, self.html = url, html

        async def text(self):
            return self.html

    class Page:
        def __init__(self, response):
            request = type("Request", (), {"get": lambda _, url: asyncio.sleep(0, response)})()
            self.context = type("Context", (), {"request": request})()

        async def goto(self, *args, **kwargs):
            pass

    detail_html = read_fixture("detail_a2p.html")
    for url, html in (
        ("https://www.k-apt.go.kr/web/main/index.do", detail_html),
        ("https://www.k-apt.go.kr/bid/bidDetail.do", "<html><body>잠시 후 다시 이용해 주세요</body></html>"),
    ):
        try:
            asyncio.run(step2_download.fetch_detail(Page(Response(url, html)), "1", False, tempfile.mkdtemp()))
        except step1_search.KaptAccessBlocked:
            continue
        raise AssertionError(url)

    async def no_external(*args):
        return [], "외부 원문 없음"

    step2_download._fetch_external_announcement, original = no_external, step2_download._fetch_external_announcement
    try:
        detail = asyncio.run(step2_download.fetch_detail(
            Page(Response("https://www.k-apt.go.kr/bid/bidDetail.do", detail_html)), "1", False, tempfile.mkdtemp()
        ))
    finally:
        step2_download._fetch_external_announcement = original
    assert detail["apt_name"] and detail["download_error"] == "외부 원문 없음", detail


def test_cached_detail_round_trip_and_missing_file():
    from app import main

    with tempfile.TemporaryDirectory() as d:
        main.CACHE_DIR, original = d, main.CACHE_DIR
        try:
            entry = os.path.join(d, "123")
            os.makedirs(entry)
            path = os.path.join(entry, "공고문.pdf")
            open(path, "wb").close()
            main._save_cached_detail("123", {"apt_name": "가", "files": [path], "download_error": None})
            assert main._load_cached_detail("123") == {"apt_name": "가", "files": [path], "download_error": None}
            os.remove(path)
            assert main._load_cached_detail("123") is None
            assert main._load_cached_detail("없음") is None
        finally:
            main.CACHE_DIR = original


def test_row_without_bid_num_fails_without_touching_cache():
    """공고번호가 없거나 경로 문자가 섞인 행은 실패로 남기고, 저장본 폴더를 지우지 않는다."""
    import asyncio

    from app import main
    from app.crawler import step1_search

    assert main._valid_bid_num("20261001150247153") and main._valid_bid_num("kg2b_141845")
    assert not any(main._valid_bid_num(v) for v in (None, "", "..", "../x", "a/b"))

    class Context:
        async def new_page(self):
            return None

        async def close(self):
            pass

    class Browser:
        async def new_context(self, **kwargs):
            return Context()

    async def no_session(page):
        pass

    with tempfile.TemporaryDirectory() as d:
        main.CACHE_DIR, original = d, main.CACHE_DIR
        step1_search.establish_session, original_session = no_session, step1_search.establish_session
        try:
            open(os.path.join(d, "kept"), "w").close()
            queue = asyncio.Queue()
            rows = [{"bid_num": ""}, {"bid_num": None}]
            for i, row in enumerate(rows):
                queue.put_nowait((i, row))
            results, job = [None, None], {"done": 0}
            asyncio.run(main._detail_worker(Browser(), queue, results, job))
            assert os.path.exists(os.path.join(d, "kept"))
        finally:
            main.CACHE_DIR = original
            step1_search.establish_session = original_session
    assert job["done"] == 2 and all(not r["success"] and "공고번호" in r["error"] for r in results)


def test_record_requirement_in_complex_count_wins_over_document_line():
    """래미안금광 공고(스캔, 글자 인식 결과): "실적" 없이 "N개 단지 이상"으로 쓴 요건 줄을 제출서류 줄보다 먼저 고른다."""
    text = (
        "3공고일현재자본금5억이상인업체\n"
        "4입찰공고일로부터최근5년간500세대이상5개단지이상아스콘보도블럭공사완료\n업체\n"
        "5제출서류\n"
        "0실적증명서1부입찰마감일로부터최근5년실적단지명세대수연락처반드시기재\n"
    )
    parsed = parse_requirements(text)
    assert parsed["record_found"] and "5개단지이상" in parsed["record"], parsed["record"]
    assert to_row_dict({"bid_num": "1", **parsed, "record": parsed["record"]})["실적"] == "500세대 5개"

    # 제출서류 줄밖에 없으면 그 줄을 쓰되 의심 사유를 붙인다
    only_doc = parse_requirements("실적증명서 1부 (최근 3년 실적 3건 기재)")
    assert only_doc["record_found"]
    row = to_row_dict({"bid_num": "1", "success": True, **only_doc})
    assert "제출서류 문장" in row["상태"]


def test_check_reason_explains_the_rule():
    """확인 필요 행은 짧은 사유와 함께, 값으로 인정하는 기준까지 안내한다 (화면에서 행을 펼치면 보임)."""
    from app.export.step4_excel import GUIDE_KEY

    # 래미안금광 공고를 고치기 전처럼: 실적 요건 줄을 못 찾고 제출서류 줄만 후보로 남은 경우
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "공고.pdf")
        original = step3_parse.extract_text
        step3_parse.extract_text = lambda p, ocr=False: ("자본금 5억 이상\n실적증명서 제출\n특허 제10-2222229호", None)
        try:
            parsed = parse_files([path], None, True)
        finally:
            step3_parse.extract_text = original
    base = {"bid_num": "1", "success": True, "announce_date": "2026-10-08", "apt_name": "래미안금광", "work_name": "공사",
            "household_count": "1098", "bid_method": "최저 낙찰", "winner": "업체", "bid_amount": "1"}
    row = to_row_dict({**base, **parsed})
    assert row["상태"] == "확인 필요: 실적 기준에 맞는 줄 없음 / 스캔 PDF(글자 인식)", row["상태"]
    guide = row[GUIDE_KEY].split("\n")
    assert "두 가지만 인정" in guide[0] and "M개 단지 이상" in guide[0] and "실적증명서 제출" in guide[0], guide
    assert "글자 인식" in guide[1]


def test_patent_number_split_across_lines():
    """특허번호가 두 줄에 걸쳐도 분석이 멈추지 않고, 걸친 두 줄을 근거로 남긴다."""
    parsed = parse_requirements("특허 공법 제10-\n1234567호 보유업체")
    assert parsed["patent_no"] == "10-1234567" and parsed["patent_no_found"]
    assert parsed["patent_no_evidence"] == "특허 공법 제10- 1234567호 보유업체"


def test_excel_keeps_text_starting_with_equals_as_text():
    """공고문·K-apt 글이 "="로 시작해도 엑셀 수식이 되지 않는다."""
    from openpyxl import load_workbook

    from app.export.step4_excel import build_excel

    row = to_row_dict({"bid_num": "1", "bid_title": "=HYPERLINK(\"http://x\")", "capital": "=== 자본금 ==="})
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "r.xlsx")
        build_excel([row], path)
        cells = list(load_workbook(path)["리스트"].iter_rows(min_row=3, values_only=False))[0]
    assert all(c.data_type != "f" for c in cells)
    assert '=HYPERLINK("http://x")' in [c.value for c in cells]


def test_ocr_text_is_saved_and_mixed_pdf_keeps_its_text():
    """글자가 조금 있는 PDF는 읽은 글자에 인식 글자를 더하고, 인식 결과는 저장해 다시 인식하지 않는다."""
    calls = []
    original = step3_parse._ocr_pdf
    step3_parse._ocr_pdf = lambda path: calls.append(path) or "실적 5건 이상"
    try:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "mixed.pdf")
            _pdf_with_text(path, "capital 5")
            first, _ = extract_text(path, ocr=True)
            second, _ = extract_text(path, ocr=True)
    finally:
        step3_parse._ocr_pdf = original
    assert "capital 5" in first and "실적 5건 이상" in first
    assert first == second and len(calls) == 1

    def broken(path):
        raise RuntimeError("인식 실패")

    step3_parse._ocr_pdf = broken
    try:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "mixed.pdf")
            _pdf_with_text(path, "capital 5")
            text, err = extract_text(path, ocr=True)
            parsed = parse_files([path], None, True)
    finally:
        step3_parse._ocr_pdf = original
    assert "capital 5" in text and err is None
    # 앞쪽만 읽었을 수 있어 "요건 없음"으로 단정하지 않는다
    assert parsed["capital"] != step3_parse.NOT_APPLICABLE and parsed["ocr_used"]


def test_hwp_table_content_extracted():
    """실제 K-apt 공고문 hwp: 참가자격(자본금/실적/특허)이 표 안에 들어있는 경우.

    hwp5txt는 표 내용을 "<표>" placeholder로만 남기고 통째로 누락시키는 문제가 있어
    hwp5html로 변환 후 파싱하도록 바꿨다. 표 안의 텍스트가 실제로 뽑히는지 확인.
    """
    path = os.path.join(FIXTURE_DIR, "requirement_in_table.hwp")
    text, err = extract_text(path)
    assert err is None, err
    assert "<표>" not in text, text
    result = parse_requirements(text)
    assert "자본금 5억원 이상" in result["capital"], result
    assert "실적 5건 이상" in result["record"], result
    assert "10-2767595" in result["patent_no"], result


def test_hwpx_text_includes_table_cells():
    """HWPX: zip 안 section XML의 문단/표 셀 텍스트를 줄 단위로 뽑아 요건을 찾는다."""
    import zipfile

    hp = 'xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph"'
    xml = (
        f'<hs:sec xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section" {hp}>'
        "<hp:p><hp:run><hp:t>5. 참가자격</hp:t></hp:run></hp:p>"
        "<hp:p><hp:run><hp:tbl><hp:tr><hp:tc><hp:subList>"
        "<hp:p><hp:run><hp:t>다. 자본금 </hp:t><hp:t>5억 이상인 업체</hp:t></hp:run></hp:p>"
        "<hp:p><hp:run><hp:t>라. 최근 5년간 실적 5건 이상</hp:t></hp:run></hp:p>"
        "</hp:subList></hp:tc></hp:tr></hp:tbl></hp:run></hp:p>"
        "</hs:sec>"
    )
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "공고문.hwpx")
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("Contents/section0.xml", xml)
        text, err = extract_text(path)
    assert err is None, err
    result = parse_requirements(text)
    assert "자본금 5억 이상" in result["capital"] and result["capital_found"], result
    assert result["record_found"], result


def _complete_row():
    return {
        "success": True,
        "announce_date": "2026-08-01",
        "apt_name": "테스트아파트",
        "work_name": "아스콘 포장공사",
        "household_count": "500",
        "capital": "자본금 5억 이상인 업체",
        "capital_found": True,
        "record": "실적 5건 이상인 업체",
        "record_found": True,
        "patent_no": "10-1234567",
        "patent_no_found": True,
        "bid_method": "최저 낙찰",
        "winner": "테스트건설",
        "bid_amount": "10,000,000",
    }


def test_row_status_normal_when_all_columns_filled():
    row = to_row_dict(_complete_row())
    assert row["상태"] == "정상", row


def test_row_status_fail_when_a_field_is_reason_not_value():
    """크롤링 자체는 성공해도, 자본금 등 값을 못 찾아 사유만 채워졌으면 "실패"로 봐야 한다."""
    row = _complete_row()
    row["capital"] = "공고문 내용에서 해당 항목 관련 문구를 찾지 못함"
    row["capital_found"] = False
    result = to_row_dict(row)
    assert result["상태"].startswith("확인 필요"), result
    assert "자본금" in result["상태"], result


def test_row_status_tiers_and_evidence():
    """공고문을 못 읽으면 "수집 실패", 값이 의심스러우면 "확인 필요", 근거 문장과 파일명은 따로 넘긴다."""
    import app.parser.step3_parse as p3

    row = {**_complete_row(), **p3._all_missing("a.pdf: 스캔 PDF")}
    assert to_row_dict(row)["상태"].startswith("수집 실패"), row

    row = _complete_row()
    row.update(capital_source="공고문.hwp", capital_amounts=["3억", "5억"])
    result = to_row_dict(row)
    assert result["상태"].startswith("확인 필요") and "3억, 5억" in result["상태"], result
    assert result["_근거_자본금"] == "근거: 자본금 5억 이상인 업체\n파일: 공고문.hwp", result

    row = _complete_row()
    row["capital"] = "자본금 500억 이상"
    assert "범위" in to_row_dict(row)["상태"]


def test_row_values_are_summarized():
    """공고일자는 날짜만, 아파트명은 "(입대의)" 제거, 자본금/실적은 핵심 수치만."""
    row = _complete_row()
    row.update(
        announce_date="2026-09-03 16:31:01",
        apt_name="더힐포레(3단지) (입대의)",
        capital="4) 자본금 : 5억원 이상인 업체",
        record="라. 사업실적: 입찰공고일 현재 최근5년간 동일공사 500세대 이상 실적5건 이상인 업체",
    )
    result = to_row_dict(row)
    assert result["공고일자"] == "2026-09-03", result
    assert result["아파트명"] == "더힐포레(3단지)", result
    assert result["자본금"] == "5억원(500,000,000원)", result
    assert result["실적"] == "500세대 5건", result
    row["record"] = "3) 사업실적 : 공고일로부터 최근 5년간 해당 면허 공사 완료 실적 5건 이상인 업체"
    assert to_row_dict(row)["실적"] == "5년 5건"


def test_capital_notation_and_wrapped_household():
    """클라이언트 요청(2026-11): 숫자 자본금은 "3억원(300,000,000원)"으로, 실적은 세대 조건이 있으면 "N세대 N건" 우선.
    실측 글자 인식 결과는 쉼표가 빠지고("300000000원") 세대 조건이 줄 끝에서 "300세"/"대이상"으로 잘려 있었다."""
    from app.parser.step3_parse import normalize_amount

    for text, expected in [
        ("300,000,000원", "3억원(300,000,000원)"),
        ("300000000원", "3억원(300,000,000원)"),
        ("3 억원", "3억원(300,000,000원)"),
        ("3억5천만원", "3억5천만원(350,000,000원)"),
        ("5천만", "5천만원(50,000,000원)"),
        ("1.5억", "1억5천만원(150,000,000원)"),
    ]:
        assert normalize_amount(text) == expected, (text, normalize_amount(text))

    parsed = parse_requirements(
        "-자본금:입찰공고일현재자본금300000000원이상인업체\n"
        "참가자격\n"
        "-사업실적:입찰공고일현재최근5년간공동주택아스콘재포장공사실적4건이상300세\n"
        "대이상5천만원이상공사\n"
        # 같은 금액을 다른 표기로 적은 줄은 "자본금 금액이 여러 개"로 세지 않는다
        "자본금 3억원 이상 확인서류\n"
    )
    assert parsed["capital_found"] and parsed["capital_amounts"] == ["3억원(300,000,000원)"], parsed
    result = to_row_dict({**_complete_row(), **parsed})
    assert result["자본금"] == "3억원(300,000,000원)", result
    assert result["실적"] == "300세대 4건", result


def test_control_characters_do_not_break_excel():
    """HWP 본문의 제어 문자가 엑셀 저장 오류("cannot be used in worksheets")로 수집 전체를 실패시키지 않는다 (실측: "방수" 검색)."""
    import tempfile

    from app.export.step4_excel import build_excel

    parsed = parse_requirements("다. 공사 공법: 아크릴그라우팅\x02 방수 공사")
    assert "\x02" not in parsed["patent_no"], parsed
    row = to_row_dict({**_complete_row(), "work_name": "옥상\x0b방수공사"})
    with tempfile.TemporaryDirectory() as d:
        build_excel([row], os.path.join(d, "result.xlsx"))


def test_client_excel_template():
    """엑셀은 의뢰처 양식: 자본금은 억 단위 숫자, 제한없음·미적용은 빈칸, 확정 안 된 값은 글자 그대로(분석표에서 확인 필요로 셈)."""
    from datetime import date

    from openpyxl import load_workbook

    from app.export.step4_excel import build_excel, export_filename, to_sheet_row

    base = {**to_row_dict(_complete_row()), "공고일자": "2026-10-01", "세대수": "1,098", "낙찰금액": "95,900,000"}
    rows = [
        {**base, "자본금": "5억원(500,000,000원)", "공법번호": "10-2767595", "실적": "500세대 5건", "낙찰업체": "가건설"},
        {**base, "자본금": "1억5천만원(150,000,000원)", "공법번호": "10-2767595, 10-2222229", "낙찰업체": "가건설"},
        {**base, "자본금": "제한없음", "공법번호": "미적용", "실적": "제한없음", "낙찰방법": "적격심사"},
        {**base, "자본금": "[확인 필요] 자본금 금액 이상", "공법번호": "", "낙찰방법": ""},
    ]
    sheet = [to_sheet_row(i, r) for i, r in enumerate(rows, start=1)]
    assert sheet[0][:2] == [1, date(2026, 10, 1)] and sheet[0][4] == 1098 and sheet[0][10] == 95900000, sheet[0]
    assert [r[5] for r in sheet] == [5, 1.5, None, "[확인 필요] 자본금 금액 이상"], sheet
    assert sheet[2][6] is None and sheet[2][7] is None and sheet[3][8] is None, sheet
    cond = {"regions": ["서울", "인천", "경기"], "keyword": "아스콘", "date_start": date(2026, 1, 1), "date_end": date(2026, 11, 3)}
    assert export_filename(cond) == "2026년도 수도권 아스콘 낙찰리스트(2026.01.01~2026.11.03).xlsx"
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "result.xlsx")
        build_excel(rows, path, cond)
        wb = load_workbook(path)
    assert wb.sheetnames == ["표지", "리스트", "분석표", "상세분석"], wb.sheetnames
    assert "입찰공고일 -낙찰공고-" in wb["표지"]["A3"].value and not wb["표지"]._images
    assert [c.value for c in wb["리스트"][2]] == ["no", "공고일자", "아파트명", "공사명", "세대수", "자본금", "실적", "공법번호", "낙찰방법", "낙찰업체", "낙찰금액"]
    formulas = [c.value for row in wb["분석표"].iter_rows() for c in row if isinstance(c.value, str) and c.value.startswith("=")]
    assert '=COUNTIF(리스트!$H$3:$H$6,"*10-2767595*")' in formulas and "=COUNTIF(리스트!$F$3:$F$6,1.5)" in formulas, formulas


def test_absent_requirement_labels():
    """요건이 없다고 판정된 칸만 제한없음/미적용으로 보이고, 못 찾은 칸은 사유가 그대로 남는다."""
    from app.parser.step3_parse import NOT_APPLICABLE, NOT_FOUND_REASON

    row = _complete_row()
    row.update(capital=NOT_APPLICABLE, record=NOT_APPLICABLE, patent_no=NOT_APPLICABLE)
    result = to_row_dict(row)
    assert (result["자본금"], result["실적"], result["공법번호"]) == ("제한없음", "제한없음", "미적용"), result
    assert result["상태"] == "정상", result
    row.update(record=NOT_FOUND_REASON, record_found=False)
    result = to_row_dict(row)
    assert result["실적"] == NOT_FOUND_REASON and result["상태"].startswith("확인 필요"), result


def test_unique_path_does_not_overwrite_same_filename():
    with tempfile.TemporaryDirectory() as d:
        first = _unique_path(d, "공고문.hwp")
        open(first, "w").close()
        second = _unique_path(d, "공고문.hwp")
        assert first != second and second.endswith("공고문_1.hwp"), second


def test_connect_retry():
    """목록 검색·세션 확보는 잠깐의 실패를 다시 시도하고, 접속 제한은 다시 시도하지 않는다."""
    import asyncio

    from app import main as m
    from app.crawler.step1_search import KaptAccessBlocked

    calls = []

    async def flaky():
        calls.append(1)
        if len(calls) < 3:
            raise TimeoutError("Timeout 30000ms exceeded")
        return "ok"

    async def blocked():
        calls.append(1)
        raise KaptAccessBlocked("제한")

    orig = m.CONNECT_RETRY_DELAYS_SEC
    m.CONNECT_RETRY_DELAYS_SEC = (0, 0)
    try:
        assert asyncio.run(m._retry("목록 검색", flaky)) == "ok" and len(calls) == 3
        calls.clear()
        try:
            asyncio.run(m._retry("세션 확보", blocked))
            raise AssertionError("접속 제한이 다시 시도됨")
        except KaptAccessBlocked:
            assert len(calls) == 1
    finally:
        m.CONNECT_RETRY_DELAYS_SEC = orig


def test_collect_request_rejects_empty_or_unknown_regions():
    from app.main import CollectRequest

    base = {"keyword": "아스콘", "date_start": "2026-01-01", "date_end": "2026-01-31"}
    for regions in ([], ["부산"]):
        try:
            CollectRequest(regions=regions, **base)
        except ValidationError:
            continue
        raise AssertionError(f"regions={regions} 가 통과되면 안 됨")
    CollectRequest(regions=["서울"], **base)


def test_search_terms_split_work_type():
    from app.main import CollectRequest, search_terms

    assert search_terms("아스콘·아스팔트") == ["아스콘", "아스팔트"]
    assert search_terms(" 에폭시 , 방수,, 에폭시") == ["에폭시", "방수"]
    assert search_terms("보도블럭") == ["보도블럭"]
    try:
        CollectRequest(regions=["서울"], keyword=" · , ", date_start="2026-01-01", date_end="2026-01-31")
    except ValidationError:
        return
    raise AssertionError("검색어가 비면 통과되면 안 됨")


def test_bid_method_uses_client_name():
    """K-apt 표기("최저 낙찰", "최저 입찰")를 분석표 수식이 세는 "최저가"로 통일한다."""
    for method, expected in (("최저 낙찰", "최저가"), ("최저낙찰", "최저가"), ("최저 입찰", "최저가"), ("적격심사", "적격심사")):
        assert to_row_dict({"bid_method": method})["낙찰방법"] == expected, method


def test_external_popup_routes():
    """원문 팝업 화면별로 공고문을 받는다: a2p 새 화면 파일첨부 표 / 처음 보는 화면(범용 다운로드, 화면 글) / 실패 시 화면 저장.

    가짜 사이트를 브라우저 안에서 흉내 내므로 K-apt·대행사에는 접속하지 않는다.
    """
    import asyncio

    from playwright.async_api import async_playwright

    from app.crawler import step2_download

    hwp = open(os.path.join(FIXTURE_DIR, "requirement_in_table.hwp"), "rb").read()
    requirement = "참가자격 " + "자본금 5억원 이상, 최근 5년간 실적 5건 이상인 업체. " * 10
    pages = {
        # a2p.kr 새 화면(A20261117131203611)의 파일첨부 표 구조. 시방서는 받지 않아야 한다
        "table": """<table class="X_documentTable__Q"><tbody>
            <tr><td>입찰공고문</td><td>공고.hwp</td><td><button onclick="location.href='/f/입찰공고문.hwp'">다운로드</button></td></tr>
            <tr><td>시방서</td><td>시방서.hwp</td><td><button onclick="location.href='/f/시방서.hwp'">다운로드</button></td></tr>
            </tbody></table>""",
        "unknown": """<button>메뉴 펼치기 첨부</button><a href="/f/서식.hwp">서식 다운로드</a>
            <a href="/f/입찰_공고문.hwp">공고문 받기</a>""",
        "text": f"<main>{requirement}</main>",
        "empty": "<p>잠시 후 다시 시도해 주세요</p>",
    }

    async def route(r):
        url = r.request.url
        if "/f/" in url:
            # 주소의 한글 파일 이름은 이미 %인코딩돼 있어 그대로 헤더에 쓴다
            name = url.rsplit("/", 1)[1]
            await r.fulfill(body=hwp, headers={"Content-Disposition": f"attachment; filename*=UTF-8''{name}"})
        else:
            await r.fulfill(body=f"<html><body>{pages[url.rsplit('/', 1)[1]]}</body></html>", content_type="text/html; charset=utf-8")

    async def run(name):
        async with async_playwright() as p:
            browser = await p.chromium.launch()
            page = await (await browser.new_context(accept_downloads=True)).new_page()
            await page.route("https://fake.test/**", route)
            await page.goto(f"https://fake.test/{name}")
            bid_dir, detail = tempfile.mkdtemp(), {}
            known_wait, step2_download.KNOWN_AFTER_LOAD_MS = step2_download.KNOWN_AFTER_LOAD_MS, 1000
            try:
                files, error = await step2_download._read_popup(page, bid_dir, detail)
                if not files:
                    await step2_download._save_failed_page(page, bid_dir)
            finally:
                step2_download.KNOWN_AFTER_LOAD_MS = known_wait
            await browser.close()
            return [os.path.basename(f) for f in files], error, detail, sorted(os.listdir(bid_dir))

    from urllib.parse import unquote

    files, error, detail, _ = asyncio.run(run("table"))
    assert [unquote(f) for f in files] == ["입찰공고문.hwp"] and error is None and "fallback_source" not in detail, (files, error)
    files, error, detail, _ = asyncio.run(run("unknown"))
    assert [unquote(f) for f in files] == ["입찰_공고문.hwp"] and detail["fallback_source"] == "범용 다운로드", (files, detail)
    files, error, detail, _ = asyncio.run(run("text"))
    assert files == [step2_download.PAGE_TEXT_FILE] and detail["fallback_source"] == "원문 화면 글", (files, detail)
    files, error, detail, saved = asyncio.run(run("empty"))
    assert not files and error == step2_download.UNKNOWN_PAGE_ERROR and "실패화면.html" in saved, (error, saved)
    # 자동 탐색으로 받은 공고는 값을 찾아도 "확인 필요"
    status = to_row_dict({"fallback_source": "범용 다운로드", "capital": "5억", "capital_found": True})["상태"]
    assert "자동 탐색" in status, status


def test_problem_report_zip():
    """문제 보고 파일: 기록 파일, 최근 작업, 실패 화면·수집 실패·확인 필요 공고만, 용량 한도를 넘는 공고는 빼고 적는다."""
    import json
    import zipfile

    from app import main

    with tempfile.TemporaryDirectory() as storage, tempfile.TemporaryDirectory() as logs:
        cache = os.path.join(storage, "cache-v1")
        link = "https://www.k-apt.go.kr/bid/bidDetail.do?bidNum={}&type=3"
        rows = [
            {"상태": "수집 실패: 첨부 없음", "공고 링크": link.format("A1")},
            {"상태": "확인 필요: 스캔 PDF(글자 인식)", "공고 링크": link.format("B2")},
            {"상태": "정상", "공고 링크": link.format("C3")},
            {"상태": "확인 필요: 큰 공고", "공고 링크": link.format("D4")},
        ]
        os.makedirs(os.path.join(storage, "job1"))
        with open(os.path.join(storage, "job1", main.JOB_RECORD_FILE), "w", encoding="utf-8") as f:
            json.dump({"status": "done", "rows": rows}, f)
        for bid, files in (("A1", {"a.pdf": 10}), ("B2", {"b.pdf": 10}), ("C3", {"c.pdf": 10}),
                           ("D4", {"d.pdf": 300}), ("E5", {"실패화면.html": 10})):
            os.makedirs(os.path.join(cache, bid))
            for name, size in files.items():
                with open(os.path.join(cache, bid, name), "wb") as f:
                    f.write(b"x" * size)
        with open(os.path.join(logs, "backend.log"), "w", encoding="utf-8") as f:
            f.write("log")
        saved = main.STORAGE_DIR, main.CACHE_DIR, main.REPORT_MAX_NOTICE_BYTES, os.environ.get("KAPT_LOG_DIR")
        main.STORAGE_DIR, main.CACHE_DIR, main.REPORT_MAX_NOTICE_BYTES = storage, cache, 100
        os.environ["KAPT_LOG_DIR"] = logs
        try:
            out = os.path.join(storage, "report.zip")
            main.build_report(out)
            names = zipfile.ZipFile(out).namelist()
            info = zipfile.ZipFile(out).read("정보.txt").decode("utf-8")
        finally:
            main.STORAGE_DIR, main.CACHE_DIR, main.REPORT_MAX_NOTICE_BYTES, log_dir = saved
            if log_dir is None:
                os.environ.pop("KAPT_LOG_DIR")
            else:
                os.environ["KAPT_LOG_DIR"] = log_dir
    assert "기록/backend.log" in names and f"작업/job1/{main.JOB_RECORD_FILE}" in names, names
    assert {"공고/A1/a.pdf", "공고/B2/b.pdf", "공고/E5/실패화면.html"} <= set(names), names
    assert not any(n.startswith(("공고/C3", "공고/D4")) for n in names), names
    assert "D4" in info and "공고 폴더: 3건" in info, info


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("test_") and callable(v)]
    for t in tests:
        t()
        print(f"OK: {t.__name__}")
    print(f"모두 통과 ({len(tests)}개)")

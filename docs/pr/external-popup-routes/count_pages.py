"""저장 공고 11건을 지금 코드로 분석: 엑셀 행과 글자 인식한 쪽 수. 사용: count_pages.py <저장본 복사 폴더> <결과 json>"""
import json, os, sys
from app.parser import step3_parse
from app.export import step4_excel

def main():
    cache, out = sys.argv[1], sys.argv[2]
    pages = [0]
    real = step3_parse._ocr_engine
    def counting():
        engine = real()
        def call(img):
            pages[0] += 1
            return engine(img)
        return call
    step3_parse._ocr_engine = counting
    rows = {}
    for bid in sorted(os.listdir(cache)):
        d = os.path.join(cache, bid)
        detail = json.load(open(os.path.join(d, "detail.json"), encoding="utf-8"))
        files = [os.path.join(d, f) for f in detail["files"]]
        parsed = step3_parse.parse_files(files, None)
        if parsed.get("needs_ocr"):
            parsed = step3_parse.parse_files(files, None, True)
        rd = step4_excel.to_row_dict({"bid_num": bid, **detail, **parsed, "success": True})
        rows[bid] = {k: v for k, v in rd.items() if not k.startswith("_근거")}
    json.dump({"ocr_pages": pages[0], "rows": rows}, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("글자 인식 쪽 수:", pages[0])

if __name__ == "__main__":
    main()

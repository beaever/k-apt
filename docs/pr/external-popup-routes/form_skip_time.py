"""서식 스캔본 건너뛰기 전/후 시간. 사용: form_skip_time.py <before|after> <저장 공고 폴더>
before는 FORM_FILE_NAME을 아무것도 안 걸리는 식으로 바꿔 이전 동작을 그대로 낸다. .ocr.txt는 매번 지운 복사본을 쓴다."""
import json, os, re, sys, time
from app.parser import step3_parse

def main():
    mode, entry = sys.argv[1], sys.argv[2]
    if mode == "before":
        step3_parse.FORM_FILE_NAME = re.compile(r"(?!x)x")
    detail = json.load(open(os.path.join(entry, "detail.json"), encoding="utf-8"))
    files = [os.path.join(entry, f) for f in detail["files"]]
    step3_parse._ocr_engine()._load_det_model(); step3_parse._ocr_engine()._load_rec_model()  # 모델 불러오기는 양쪽 같아 뺀다
    wall, cpu = time.perf_counter(), time.process_time()
    parsed = step3_parse.parse_files(files, None, True)
    print(json.dumps({"mode": mode, "wall": round(time.perf_counter() - wall, 2), "cpu": round(time.process_time() - cpu, 2),
                      "capital": parsed["capital"][:30], "record": parsed["record"][:30], "patent": parsed["patent_no"][:30]}, ensure_ascii=False))

if __name__ == "__main__":
    main()

"""해상도별 글자 인식 시간(앞 2쪽)과 모델 불러오기 시간. 사용: bench2.py <scale> <pdf>..."""
import json, sys, time
import pypdfium2

def main():
    scale, pdfs = float(sys.argv[1]), sys.argv[2:]
    t = time.monotonic()
    from rapidocr import LangRec, ModelType, OCRVersion, RapidOCR
    engine = RapidOCR(params={"Rec.lang_type": LangRec.KOREAN, "Rec.ocr_version": OCRVersion.PPOCRV5,
                              "Rec.model_type": ModelType.MOBILE, "Global.use_cls": False})
    engine._load_det_model(); engine._load_rec_model()
    load = time.monotonic() - t
    pages, texts = [], []
    for pdf in pdfs:
        doc = pypdfium2.PdfDocument(pdf)
        for i in range(min(2, len(doc))):
            t = time.monotonic()
            res = engine(doc[i].render(scale=scale).to_numpy()[:, :, ::-1])
            pages.append(round(time.monotonic() - t, 2))
            texts.append("\n".join(res.txts or []))
    print(json.dumps({"scale": scale, "load": round(load, 2), "pages": pages, "total": round(sum(pages), 1), "texts": texts}, ensure_ascii=False))

if __name__ == "__main__":
    main()

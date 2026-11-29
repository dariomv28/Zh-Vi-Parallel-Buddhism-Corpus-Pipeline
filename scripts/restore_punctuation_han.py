# -*- coding: utf-8 -*-
"""
Khôi phục dấu ngắt câu (。、) cho các trang OCR Hán bị mất dấu câu (mật độ < 1 dấu / 15 chữ).

- Chỉ CHÈN dấu câu, không được sửa/thêm/bớt chữ: sau khi gọi LLM, chuỗi chữ Hán (bỏ dấu câu)
  phải trùng khớp 100% với bản gốc, nếu không trang được giữ nguyên.
- Mô hình: Gemini (xoay vòng key như phase4), mặc định gemini-3.5-flash-lite.
- Bản gốc trước khi chèn dấu được lưu ở 02_ocr_tho/han_before_punct/.

  BOOK_CONFIG=configs/Q1.json python scripts/restore_punctuation_han.py
"""
import os
import re
import sys
import json
import time
import shutil
import argparse

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from book_config import load_book_config
from google import genai

PUNCT = "。、"
PROMPT = """Bạn là chuyên gia hiệu đính cổ văn Hán (thư tín của Ấn Quang Pháp Sư).
Văn bản dưới đây là OCR một trang sách in mộc bản, đã mất toàn bộ dấu ngắt câu.
Hãy CHỈ chèn dấu 。 (hết câu / hết ý) và 、 (ngắt nhịp ngắn) vào đúng vị trí ngữ pháp, theo lối chấm câu của sách
(khoảng 1 dấu sau mỗi 4-8 chữ). BẮT BUỘC dùng 。 ở cuối MỖI câu trọn ý (khoảng 1 dấu 。 sau mỗi 15-30 chữ);
chỉ dùng 、 cho chỗ ngắt nhịp bên trong câu.
TUYỆT ĐỐI không thêm, bớt, sửa, đổi thứ tự hay chuẩn hóa bất kỳ chữ Hán nào (kể cả chữ dị thể, chữ nghi sai).
Giữ nguyên các dòng (mỗi dòng ra tương ứng một dòng vào). Chỉ trả về văn bản đã chèn dấu, không giải thích.

VĂN BẢN:
{text}"""


def load_keys(env_file):
    keys = []
    for k in os.environ.get("GEMINI_API_KEYS", "").split(","):
        if k.strip() and k.strip() not in keys:
            keys.append(k.strip())
    if os.path.exists(env_file):
        for line in open(env_file, encoding="utf-8"):
            line = line.strip()
            if line.startswith("GEMINI_API_KEYS="):
                for k in line.split("=", 1)[1].split(","):
                    if k.strip() and k.strip() not in keys:
                        keys.append(k.strip())
            elif line.startswith("GEMINI_API_KEY="):
                k = line.split("=", 1)[1].strip()
                if k and k not in keys:
                    keys.append(k)
    return keys


def strip_punct(t):
    return re.sub(r"[。、，,．.\s]", "", t)


def main():
    cfg = load_book_config()
    if cfg is None:
        raise SystemExit("Cần đặt BOOK_CONFIG")
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="gemini-3.5-flash-lite")
    ap.add_argument("--pages", default="", help="Mặc định: tự phát hiện trang thiếu dấu câu")
    ap.add_argument("--min-stop-ratio", type=float, default=0.0,
                    help="Số dấu 。 tối thiểu / số chữ (0 = chấp nhận chỉ có 、; flash-lite thường chỉ chèn 、)")
    args = ap.parse_args()

    from book_config import parse_page_set, BASE_DIR
    han_dir = cfg["_book_dir"] / "02_ocr_tho" / "han"
    bak_dir = cfg["_book_dir"] / "02_ocr_tho" / "han_before_punct"
    bak_dir.mkdir(parents=True, exist_ok=True)

    if args.pages:
        pages = sorted(parse_page_set(args.pages))
    else:
        pages = []
        for p in range(cfg["zh_content_start"], cfg["zh_content_end"] + 1):
            t = (han_dir / f"page_{p:04d}.txt").read_text(encoding="utf-8")
            n = len(re.findall(r"[㐀-鿿]", t))
            if n > 50 and sum(t.count(c) for c in PUNCT) < n / 15:
                pages.append(p)
    print(f"Các trang cần khôi phục dấu câu: {pages}")

    keys = load_keys(str(BASE_DIR / ".env"))
    clients = [genai.Client(api_key=k, http_options={"timeout": 120000, "retry_options": {"attempts": 1}}) for k in keys]
    log_path = cfg["_metadata_dir"] / "punct_restore_log.json"
    log = json.loads(log_path.read_text(encoding="utf-8")) if log_path.exists() else {}

    for p in pages:
        f = han_dir / f"page_{p:04d}.txt"
        orig = f.read_text(encoding="utf-8")
        ok = False
        for attempt in range(6):
            client = clients[attempt % len(clients)]
            try:
                r = client.interactions.create(model=args.model, input=PROMPT.format(text=orig.strip()),
                                               generation_config={"thinking_level": "minimal"}, store=False)
                out = r.output_text.strip().strip("`").strip()
            except Exception as e:
                print(f"  Trang {p} lần {attempt + 1}: lỗi API {str(e)[:100]}")
                time.sleep(5)
                continue
            out = out.replace("，", "、").replace(",", "、")
            n_han = len(strip_punct(orig))
            if out.count("。") < n_han * args.min_stop_ratio:
                print(f"  Trang {p} lần {attempt + 1}: quá ít dấu 。 ({out.count('。')}) -> thử lại.")
                continue
            if strip_punct(out) == strip_punct(orig):
                n_p = sum(out.count(c) for c in PUNCT)
                shutil.copy2(f, bak_dir / f.name)
                f.write_text(out + "\n", encoding="utf-8")
                log[str(p)] = {"model": args.model, "punct_added": n_p, "status": "ok"}
                print(f"  [OK] Trang {p}: chèn {n_p} dấu câu, chuỗi chữ Hán giữ nguyên 100%.")
                ok = True
                break
            print(f"  Trang {p} lần {attempt + 1}: kết quả làm thay đổi chữ Hán -> bỏ, thử lại.")
        if not ok:
            log[str(p)] = {"model": args.model, "status": "failed_kept_original"}
        log_path.write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()

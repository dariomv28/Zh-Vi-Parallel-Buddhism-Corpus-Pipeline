# -*- coding: utf-8 -*-
"""
Ghép nguồn OCR Hán cho một quyển (dùng sau phase3_ocr_han.py, trước phase3_clean_and_segment_han.py).

- Nguồn 1 (mặc định): kết quả Gemini của phase3_ocr_han.py, lưu ở 02_ocr_tho/han_gemini/page_XXXX.txt
- Nguồn 2 (tùy chọn): bản OCR đã hiệu đính thủ công theo từng trang (thư mục page_NNN/clean.txt,
  ví dụ OCR_FULL của Quyển 1 — PaddleOCR-VL + đối chiếu ảnh gốc từng cột), dùng cho các trang --verified-pages.
- Đầu ra: 02_ocr_tho/han/page_XXXX.txt (đầu vào chuẩn của các bước sau) + metadata/<Qx>/ocr_sources.json

Chuẩn hóa bản hiệu đính về quy ước của pipeline: dấu chấm nhỏ '．' -> '、', ngoặc tiểu chú 〔〕 -> （）.

Ví dụ (Quyển 1):
  BOOK_CONFIG=configs/Q1.json python scripts/merge_ocr_sources.py \
      --verified-root ../OCR_FULL --verified-pages 17-113
"""
import os
import re
import sys
import json
import shutil
import argparse
import difflib
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from book_config import load_book_config, parse_page_set, BASE_DIR

HAN_RE = re.compile(r"[㐀-鿿\U00020000-\U0002ffff]")


def han_only(t):
    return "".join(HAN_RE.findall(t))


def normalize_verified(text):
    text = text.replace("．", "、").replace("〔", "（").replace("〕", "）")
    lines = [re.sub(r"\s+", "", l) for l in text.splitlines()]
    return "\n".join(l for l in lines if l) + "\n"


def main():
    cfg = load_book_config()
    if cfg is None:
        raise SystemExit("Cần đặt BOOK_CONFIG (ví dụ configs/Q1.json)")
    ap = argparse.ArgumentParser()
    ap.add_argument("--verified-root", default="", help="Thư mục chứa page_NNN/clean.txt đã hiệu đính")
    ap.add_argument("--verified-pages", default="", help="Các trang lấy từ bản hiệu đính, ví dụ 17-113")
    args = ap.parse_args()

    book_dir = cfg["_book_dir"]
    gem_dir = book_dir / "02_ocr_tho" / "han_gemini"
    out_dir = book_dir / "02_ocr_tho" / "han"
    if not gem_dir.exists():
        # Lần đầu: chuyển kết quả Gemini sang han_gemini/ để giữ nguyên bản gốc
        shutil.move(str(out_dir), str(gem_dir))
    out_dir.mkdir(parents=True, exist_ok=True)

    verified_pages = parse_page_set(args.verified_pages)
    vroot = Path(args.verified_root) if args.verified_root else None
    if vroot and not vroot.is_absolute():
        vroot = BASE_DIR / vroot

    needed = parse_page_set(cfg["zh_intro_pages"]) | set(range(cfg["zh_content_start"], cfg["zh_content_end"] + 1))
    sources, agreement = {}, {}
    missing = []
    for p in sorted(needed):
        dst = out_dir / f"page_{p:04d}.txt"
        gem = gem_dir / f"page_{p:04d}.txt"
        ver = vroot / f"page_{p:03d}" / "clean.txt" if vroot else None
        if p in verified_pages and ver is not None and ver.exists():
            vtxt = normalize_verified(ver.read_text(encoding="utf-8"))
            dst.write_text(vtxt, encoding="utf-8")
            sources[p] = "verified_manual"
            if gem.exists():
                a, b = han_only(vtxt), han_only(gem.read_text(encoding="utf-8"))
                sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
                m = sum(x.size for x in sm.get_matching_blocks())
                agreement[p] = round(100.0 * m / max(len(a), len(b), 1), 2)
        elif gem.exists():
            shutil.copy2(gem, dst)
            sources[p] = "gemini"
        elif ver is not None and ver.exists():
            # Gemini hết hạn mức / trượt QA cho trang này -> dùng bản nháp (chưa đối chiếu ảnh) của nguồn 2
            dst.write_text(normalize_verified(ver.read_text(encoding="utf-8")), encoding="utf-8")
            sources[p] = "fallback_unverified_draft"
        else:
            missing.append(p)

    meta = cfg["_metadata_dir"] / "ocr_sources.json"
    meta.write_text(json.dumps({
        "verified_root": str(vroot) if vroot else None,
        "sources": {str(k): v for k, v in sources.items()},
        "gemini_vs_verified_char_agreement_pct": {str(k): v for k, v in agreement.items()},
        "missing_pages": missing,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    n_ver = sum(1 for v in sources.values() if v == "verified_manual")
    n_gem = sum(1 for v in sources.values() if v == "gemini")
    n_fb = sum(1 for v in sources.values() if v == "fallback_unverified_draft")
    print(f"Đã ghép {len(sources)} trang -> {out_dir} (hiệu đính: {n_ver}, Gemini: {n_gem}, "
          f"bản nháp dự phòng: {n_fb}); thiếu: {missing}")
    if agreement:
        avg = sum(agreement.values()) / len(agreement)
        print(f"Độ khớp ký tự Gemini so với bản hiệu đính trên {len(agreement)} trang: trung bình {avg:.2f}%")
    if missing:
        raise SystemExit(f"Thiếu OCR cho các trang: {missing}")


if __name__ == "__main__":
    main()

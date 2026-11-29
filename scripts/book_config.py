# -*- coding: utf-8 -*-
"""
Cấu hình theo quyển (Q1, Q2, Q3, Q4).

Mặc định các script dùng configs/Q1.json (Quyển 1). Để chạy cho quyển khác, trỏ BOOK_CONFIG tới
file JSON tương ứng trong configs/, ví dụ:
    BOOK_CONFIG=configs/Q2.json python scripts/phase1_inventory_and_anchors.py
"""
import os
import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
# Repo này chỉ chứa dữ liệu Quyển 1: mặc định dùng configs/Q1.json (đặt BOOK_CONFIG để chọn quyển khác)
DEFAULT_CONFIG = "configs/Q1.json"


def parse_page_set(spec) -> set:
    pages = set()
    if not spec:
        return pages
    if isinstance(spec, (list, tuple, set)):
        return set(int(x) for x in spec)
    for part in str(spec).split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            s, e = part.split("-", 1)
            pages.update(range(int(s), int(e) + 1))
        else:
            pages.add(int(part))
    return pages


def load_book_config():
    """Trả về dict cấu hình, hoặc None nếu không đặt BOOK_CONFIG (giữ hành vi Quyển 3)."""
    path = os.environ.get("BOOK_CONFIG", "").strip() or DEFAULT_CONFIG
    if path.lower() == "none":
        return None
    p = Path(path)
    if not p.is_absolute():
        p = BASE_DIR / p
    cfg = json.loads(p.read_text(encoding="utf-8"))
    # Thiết lập các biến môi trường mặc định để các script dùng chung đường dẫn
    book_dir = BASE_DIR / cfg["book_dir_name"]
    meta = BASE_DIR / cfg.get("metadata_dir", "metadata")
    os.environ.setdefault("BOOK_DIR_NAME", cfg["book_dir_name"])
    os.environ.setdefault("VI_PDF_PATH", str(book_dir / "01_nguon" / "viet" / cfg["vi_pdf_name"]))
    os.environ.setdefault("ZH_PDF_PATH", str(book_dir / "01_nguon" / "han" / cfg["zh_pdf_name"]))
    os.environ.setdefault("ANCHOR_MAP_PATH", str(meta / "anchor_map.json"))
    os.environ.setdefault("INVENTORY_MD_PATH", str(meta / "kiem_ke_nguon.md"))
    os.environ.setdefault("VIET_ARTICLES_JSON", str(meta / "viet_articles.json"))
    os.environ.setdefault("HAN_ARTICLES_JSON", str(meta / "han_articles.json"))
    os.environ.setdefault("CACHE_JSON", str(meta / "aligned_articles_cache.json"))
    os.environ.setdefault("OCR_LOG_FILE", str(meta / "ocr_han_log.json"))
    tag = cfg.get("volume", "QX")
    os.environ.setdefault("OUTPUT_TSV", str(book_dir / "04_dong_hang" / f"AQPSVS_{tag}_parallel.tsv"))
    os.environ.setdefault("OUTPUT_XLSX", str(book_dir / "04_dong_hang" / f"AQPSVS_{tag}_parallel.xlsx"))
    os.environ.setdefault("OUTPUT_BOOK_NAME", cfg["output_book_name"])
    cfg["_metadata_dir"] = meta
    cfg["_book_dir"] = book_dir
    return cfg

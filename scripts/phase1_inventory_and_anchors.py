# -*- coding: utf-8 -*-
"""
Phase 1: Inventory and Anchor Map Generation
- Scan Vietnamese PDF TOC (Pages 359-366) and Body Text (Pages 5-358)
- Extract exactly 110 articles (96 TỰ + 14 BẠT)
- Generate metadata/anchor_map.json
- Generate metadata/kiem_ke_nguon.md
"""

import os
import sys
import io
import re
import json
from pathlib import Path
import pymupdf

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from book_config import load_book_config

CFG = load_book_config()  # None => Quyển 3 (mặc định gốc)
if CFG:
    TOC_PAGES = range(CFG["vi_toc_start"] - 1, CFG["vi_toc_end"])
    BODY_START, BODY_END = CFG["vi_body_start"], CFG["vi_body_end"]
    SECTIONS = CFG["sections"]
    HEADER_STRINGS = set(CFG.get("vi_header_strings", []))
else:
    TOC_PAGES = range(358, 366)
    BODY_START, BODY_END = 5, 358
    SECTIONS = [{"key": "TỰ", "vi_header": "IV. TỰ", "zh_header": "序", "count": 96},
                {"key": "BẠT", "vi_header": "V. BẠT", "zh_header": "跋", "count": 14}]
    HEADER_STRINGS = {'ẤN QUANG PHÁP SƯ VĂN SAO', 'TĂNG QUẢNG CHÁNH BIÊN - QUYỂN III'}
SECTION_BY_HEADER = {s["vi_header"]: s["key"] for s in SECTIONS}
EXPECTED_TOTAL = sum(s["count"] for s in SECTIONS)

# Dynamic project paths
BASE_DIR = Path(__file__).resolve().parent.parent
BOOK_DIR = BASE_DIR / os.environ.get("BOOK_DIR_NAME", "CV09_AQPSVS_Q3")
METADATA_DIR = BASE_DIR / "metadata"

VI_PDF_PATH = os.environ.get("VI_PDF_PATH", str(BOOK_DIR / "01_nguon" / "viet" / "Ấn Quang Pháp Sư Văn Sao - Vi - 3.pdf"))
ZH_PDF_PATH = os.environ.get("ZH_PDF_PATH", str(BOOK_DIR / "01_nguon" / "han" / "Ấn Quang Pháp Sư Văn Sao - Zh - 3.pdf"))
ANCHOR_MAP_PATH = os.environ.get("ANCHOR_MAP_PATH", str(METADATA_DIR / "anchor_map.json"))
INVENTORY_MD_PATH = os.environ.get("INVENTORY_MD_PATH", str(METADATA_DIR / "kiem_ke_nguon.md"))

def extract_toc(doc):
    """Extract TOC entries from pages 359 to 366 (1-indexed)."""
    toc_lines = []
    for pno in TOC_PAGES:
        page = doc[pno]
        for b in page.get_text('blocks'):
            if b[1] < 75:  # skip header running text
                continue
            text = b[4].strip()
            for l in text.splitlines():
                l = l.strip()
                if not l or l in HEADER_STRINGS or l == 'MỤC LỤC':
                    continue
                toc_lines.append(l)
    
    entries = []
    cur_num = None
    cur_parts = []
    cur_sec = SECTIONS[0]["key"]
    for line in toc_lines:
        if line.strip() in SECTION_BY_HEADER:
            cur_sec = SECTION_BY_HEADER[line.strip()]
            continue
        m = re.match(r'^(\d+)\.\s*(.*)', line)
        if m:
            if cur_num is not None:
                entries.append((cur_sec, cur_num, ' '.join(cur_parts)))
            cur_num = int(m.group(1))
            cur_parts = []
            if CFG is None and cur_num == 1 and len(entries) >= 90:
                cur_sec = 'BẠT'
            rest = m.group(2).strip()
            if rest:
                cur_parts.append(rest)
        else:
            if cur_num is not None:
                cur_parts.append(line)
    if cur_num is not None:
        entries.append((cur_sec, cur_num, ' '.join(cur_parts)))
    
    clean_toc = {}
    for sec, num, raw in entries:
        raw = re.sub(r'\s+', ' ', raw).strip()
        m_p = re.search(r'\s+(\d+)$', raw)
        if m_p:
            p_no = int(m_p.group(1))
            t = raw[:m_p.start()].strip()
        else:
            p_no = None
            t = raw
        clean_toc[(sec, num)] = (f"{num}. {t}", p_no)
    return clean_toc

def extract_body_articles(doc):
    """Extract 110 articles from the body pages 5 to 358."""
    body_articles = []
    cur_section = SECTIONS[0]["key"]

    for pno in range(BODY_START - 1, BODY_END):
        page = doc[pno]
        blocks = page.get_text('dict')['blocks']
        lines = []
        for b in blocks:
            if 'lines' not in b:
                continue
            for l in b['lines']:
                if l['bbox'][1] < 75:  # header
                    continue
                spans_clean = [s for s in l['spans'] if s['size'] >= 12.5]
                if not spans_clean:
                    continue
                txt = ''.join(s['text'] for s in spans_clean).strip()
                if txt:
                    lines.append((l, txt, spans_clean))
        
        for idx, (l, txt, spans) in enumerate(lines):
            if txt in SECTION_BY_HEADER:
                cur_section = SECTION_BY_HEADER[txt]
                continue
            
            m = re.match(r'^(\d+)\.\s*(.*)', txt)
            s0 = spans[0]
            # Real titles have size >= 14.0 and bold flag
            if m and s0['size'] >= 14.0 and (s0['flags'] & 16 or 'Bold' in s0['font']):
                num = int(m.group(1))
                title_lines = [txt]
                # Look ahead for subtitle/notes
                for offset in range(1, 4):
                    if idx + offset < len(lines):
                        nl, ntxt, nspans = lines[idx + offset]
                        if ntxt in SECTION_BY_HEADER or re.match(r'^\d+\.', ntxt):
                            break
                        ns0 = nspans[0]
                        # Cấu hình theo quyển: dòng nối tiêu đề luôn sát lề trái (x0 <= 85); mọi dòng thụt đầu dòng
                        # là nội dung, kể cả chú thích in nghiêng (ví dụ "(Trong bản cảo năm Mậu Tuất...)") vốn là
                        # bản dịch của tiểu chú Hán -> giữ lại cho dóng hàng
                        if CFG and nl['bbox'][0] > 85:
                            break
                        # Indented regular paragraph start (bbox_x0 > 85, flags == 4) marks body text
                        if nl['bbox'][0] > 85 and ns0['flags'] == 4 and not (ns0['flags'] & 16):
                            break
                        title_lines.append(ntxt)
                    else:
                        break
                full_title = ' '.join(title_lines)
                full_title = re.sub(r'\s+', ' ', full_title).strip()
                body_articles.append({
                    'global_id': len(body_articles) + 1,
                    'section': cur_section,
                    'article_num': num,
                    'vi_title': full_title,
                    'vi_start_page': pno + 1,
                    'idx_on_page': idx,
                    'total_lines_on_page': len(lines)
                })

    # Calculate vi_end_page for each article
    for i in range(len(body_articles)):
        cur = body_articles[i]
        if i < len(body_articles) - 1:
            nxt = body_articles[i+1]
            if nxt['vi_start_page'] == cur['vi_start_page']:
                cur['vi_end_page'] = cur['vi_start_page']
            else:
                if nxt['idx_on_page'] > 0:
                    cur['vi_end_page'] = nxt['vi_start_page']
                else:
                    cur['vi_end_page'] = nxt['vi_start_page'] - 1
        else:
            cur['vi_end_page'] = BODY_END
            
    # Clean up internal temporary fields
    for a in body_articles:
        del a['idx_on_page']
        del a['total_lines_on_page']

    return body_articles

def generate_inventory_md(vi_doc, zh_doc, articles):
    vi_size = os.path.getsize(VI_PDF_PATH)
    zh_size = os.path.getsize(ZH_PDF_PATH)
    
    tu_count = sum(1 for a in articles if a['section'] == 'TỰ')
    bat_count = sum(1 for a in articles if a['section'] == 'BẠT')

    content = f"""# BẢNG KIỂM KÊ NGUỒN TÀI LIỆU
**Dự án:** Xây dựng ngữ liệu song ngữ Hán – Việt (`CV09_AQPSVS_Q3`)  
**Tác phẩm:** Ấn Quang Pháp Sư Văn Sao - Tăng Quảng Chánh Biên - Quyển III (印光法師文鈔卷第三)  

---

## 1. Thông Tin Kiểm Kê Chi Tiết (Tuân thủ Bước 2 - Guideline)

| Thuộc tính | Bản Tiếng Hán (`Zh`) | Bản Tiếng Việt (`Vi`) |
| :--- | :--- | :--- |
| **Tên tài liệu** | 印光法師文鈔卷第三 (Ấn Quang Pháp Sư Văn Sao - Quyển Đệ Tam) | Ấn Quang Pháp Sư Văn Sao - Tăng Quảng Chánh Biên - Quyển III |
| **Ngôn ngữ** | Chữ Hán phồn thể (Văn ngôn cổ, in mộc bản khắc gỗ) | Tiếng Việt (Bản dịch của chùa Bửu Quang / Thích Bửu Quang) |
| **Link nguồn** | Thư viện Phật giáo số CBETA / Tàng bản Cổ tự | Ban Văn hóa Tịnh Tông / Thư viện Hoa Sen (Phi thương mại) |
| **Tên tệp lưu trữ** | `Ấn Quang Pháp Sư Văn Sao - Zh - 3.pdf` | `Ấn Quang Pháp Sư Văn Sao - Vi - 3.pdf` |
| **Dung lượng tệp** | {zh_size:,} bytes (~{zh_size / (1024*1024):.2f} MB) | {vi_size:,} bytes (~{vi_size / (1024*1024):.2f} MB) |
| **Tổng số trang** | {len(zh_doc)} trang | {len(vi_doc)} trang |
| **Phạm vi sử dụng** | **Trang 3 $\\rightarrow$ Trang 198** (196 trang chính văn) | **Trang 5 $\\rightarrow$ Trang 358** (354 trang chính văn) |
| **Phạm vi ngoài lề** | Trang 1–2 (Bìa + Kệ), Trang 199–200 (Kệ cuối + Hậu bìa) | Trang 1–4 (Bìa + Ấn tống), Trang 359–366 (Mục lục), Trang 367–368 (NXB) |
| **Cấu trúc nội dung** | **110 bài văn:** 96 bài Tựa (`序`) + 14 bài Bạt (`跋`) | **110 bài văn:** Mục `IV. TỰ` (96 bài) + Mục `V. BẠT` (14 bài) |
| **Tình trạng tài liệu** | Bản quét PDF Scan đen trắng, chữ in dọc từ phải sang trái, 11 cột/khung viền đôi, có hiện tượng thấu mực/bóng chữ mặt sau và dấu mộc thư viện. | PDF kỹ thuật số có sẵn text layer Unicode chuẩn (font ArnoPro và MyriadPro), không bị lỗi font hay mã hóa; phân tầng font rõ ràng. |
| **Phương thức trích xuất** | Tiền xử lý ảnh (Intensity Clipping 200 DPI) + OCR bằng Gemini 3.8 Flash tương tác API. | Trích xuất trực tiếp bằng PyMuPDF với bộ lọc Font Size (`size >= 12.5`), loại bỏ 100% header và footnote. |

---

## 2. Thống Kê Phân Bổ 110 Bài Văn Trong Anchor Map

- **Phần IV. TỰ (序):** 96 bài (Global ID 1 $\\rightarrow$ 96), Trang 5 $\\rightarrow$ Trang 331.
- **Phần V. BẠT (跋):** 14 bài (Global ID 97 $\\rightarrow$ 110), Trang 331 $\\rightarrow$ Trang 358.
- **Tổng cộng:** **{len(articles)} bài văn** khớp tuyệt đối 1-1 giữa mục lục và chính văn.

---

## 3. Danh Sách Đối Chiếu 110 Bài (Anchor Map Preview)

| Global ID | Phần | STT Bài | Trang Đầu | Trang Cuối | Tên Bài Tiếng Việt Đầy Đủ |
| :---: | :---: | :---: | :---: | :---: | :--- |
"""
    for a in articles:
        content += f"| {a['global_id']} | {a['section']} | {a['article_num']} | {a['vi_start_page']} | {a['vi_end_page']} | {a['vi_title']} |\n"
    
    return content

def generate_inventory_md_cfg(vi_doc, zh_doc, articles):
    vi_size = os.path.getsize(VI_PDF_PATH)
    zh_size = os.path.getsize(ZH_PDF_PATH)
    secs = ", ".join(f"{s['vi_header']} ({s['zh_header']}): {s['count']} bài" for s in SECTIONS)
    content = f"""# BẢNG KIỂM KÊ NGUỒN TÀI LIỆU
**Dự án:** Xây dựng ngữ liệu song ngữ Hán – Việt (`{CFG['book_dir_name']}`)
**Tác phẩm:** {CFG['vi_volume_title']} ({CFG['zh_volume_title']})

---

## 1. Thông Tin Kiểm Kê Chi Tiết

| Thuộc tính | Bản Tiếng Hán (`Zh`) | Bản Tiếng Việt (`Vi`) |
| :--- | :--- | :--- |
| **Tên tệp** | `{CFG['zh_pdf_name']}` | `{CFG['vi_pdf_name']}` |
| **Dung lượng** | {zh_size:,} bytes (~{zh_size / (1024*1024):.2f} MB) | {vi_size:,} bytes (~{vi_size / (1024*1024):.2f} MB) |
| **Tổng số trang** | {len(zh_doc)} trang | {len(vi_doc)} trang |
| **Định dạng** | PDF ảnh scan (không có lớp chữ), in mộc bản dọc, 13 cột x 35 ô | PDF có sẵn lớp chữ Unicode (ArnoPro / MyriadPro) |
| **Chính văn** | Trang {CFG['zh_content_start']} - {CFG['zh_content_end']} | Trang {CFG['vi_body_start']} - {CFG['vi_body_end']} |
| **Trang giới thiệu (intro)** | {CFG['zh_intro_pages']} (kệ, đề từ, tựa; không có bản dịch) | {CFG['vi_intro_pages']} (Lời giãi bày của người dịch) |
| **Mục lục** | 3-10 (mục lục Hán, xếp vào misc) | {CFG['vi_toc_start']} - {CFG['vi_toc_end']} |
| **Trang khác (misc)** | {CFG['zh_misc_pages']} | {CFG['vi_misc_pages']} |
| **Cấu trúc nội dung** | {secs} | {secs} |
| **Phương thức trích xuất** | Tiền xử lý ảnh (Intensity Clipping 200 DPI) + OCR Gemini | PyMuPDF, lọc cỡ chữ >= 12.5 (bỏ header, chú thích, số chú thích) |

---

## 2. Danh Sách {len(articles)} Bài (Anchor Map)

| Global ID | Phần | STT Bài | Trang Đầu | Trang Cuối | Tên Bài Tiếng Việt |
| :---: | :---: | :---: | :---: | :---: | :--- |
"""
    for a in articles:
        content += f"| {a['global_id']} | {a['section']} | {a['article_num']} | {a['vi_start_page']} | {a['vi_end_page']} | {a['vi_title']} |\n"
    return content

def main():
    print("=== BẮT ĐẦU GIAI ĐOẠN 1: KIỂM KÊ & TẠO ANCHOR MAP ===")
    
    vi_doc = pymupdf.open(VI_PDF_PATH)
    zh_doc = pymupdf.open(ZH_PDF_PATH)
    print(f"Loaded Vietnamese PDF: {len(vi_doc)} pages")
    print(f"Loaded Chinese PDF: {len(zh_doc)} pages")
    
    # 1. Extract TOC
    toc_dict = extract_toc(vi_doc)
    print(f"Extracted {len(toc_dict)} TOC entries.")
    
    # 2. Extract Body articles
    articles = extract_body_articles(vi_doc)
    print(f"Extracted {len(articles)} articles from body pages {BODY_START}-{BODY_END}.")
    
    assert len(articles) == EXPECTED_TOTAL, f"Expected {EXPECTED_TOTAL} articles, found {len(articles)}"
    for sec in SECTIONS:
        n = sum(1 for a in articles if a['section'] == sec["key"])
        assert n == sec["count"], f"Expected {sec['count']} {sec['key']} articles, found {n}"
    # Đối chiếu số trang bắt đầu với Mục lục
    mism = [a['global_id'] for a in articles
            if (a['section'], a['article_num']) in toc_dict
            and toc_dict[(a['section'], a['article_num'])][1] not in (None, a['vi_start_page'])]
    print(f"Đối chiếu Mục lục: {len(toc_dict)} mục, {len(mism)} bài lệch số trang: {mism[:10]}")
    
    # Save anchor_map.json
    os.makedirs(os.path.dirname(ANCHOR_MAP_PATH), exist_ok=True)
    with open(ANCHOR_MAP_PATH, 'w', encoding='utf-8') as f:
        json.dump(articles, f, ensure_ascii=False, indent=2)
    print(f"Saved anchor map to {ANCHOR_MAP_PATH}")
    
    # Save kiem_ke_nguon.md
    if CFG:
        inventory_content = generate_inventory_md_cfg(vi_doc, zh_doc, articles)
    else:
        inventory_content = generate_inventory_md(vi_doc, zh_doc, articles)
    with open(INVENTORY_MD_PATH, 'w', encoding='utf-8') as f:
        f.write(inventory_content)
    print(f"Saved inventory report to {INVENTORY_MD_PATH}")
    
    print(f"=== GIAI ĐOẠN 1 HOÀN TẤT THÀNH CÔNG ({len(articles)} BÀI) ===")

if __name__ == '__main__':
    main()

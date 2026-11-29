# Ngữ liệu song song Hán – Quốc ngữ: Ấn Quang Pháp Sư Văn Sao – Quyển 1

Xây dựng bộ dữ liệu song song Hán – Việt cấp độ câu cho **Ấn Quang Pháp Sư Văn Sao – Tăng Quảng Chánh Biên – Quyển I**
(`印光法師文鈔卷第一`, mục `書一` – 90 bức thư), đề tài **CV09**, mã tác phẩm **AQPSVS_Q1**.

Pipeline dựa trên pipeline chung của nhóm (bản gốc làm cho Quyển 3), được tham số hóa theo quyển qua file cấu hình
`configs/Q1.json` và bổ sung các bước ghép nguồn OCR, khôi phục dấu câu và hiệu đính dóng hàng.

---

## 1. Kết quả

| Hạng mục | Giá trị |
| :--- | :--- |
| Nguồn Hán | `Ấn Quang Pháp Sư Văn Sao - Zh - 1.pdf` – 216 trang, PDF ảnh scan, in mộc bản dọc 13 cột × 35 ô |
| Nguồn Việt | `Ấn Quang Pháp Sư Văn Sao - Vi - 1.pdf` – 372 trang, PDF có sẵn lớp chữ Unicode |
| Phạm vi | 90 bài (thư); Hán trang 17–214, Việt trang 9–366 |
| Văn bản sạch | ~100.000 chữ Hán (6.176 mệnh đề) · 3.558 câu Việt |
| Dóng hàng | **3.040 cặp** (gồm 1 đại mục `書一` ⇄ `I. THƯ TỪ` và 90 cặp tiêu đề) |
| Bảo toàn chữ Hán | 3.040/3.040 vế Hán là chuỗi con nguyên văn của văn bản Hán sạch |
| Tự đánh giá | Chấm tay 110 cặp ngẫu nhiên: 108 đúng; ước lượng độ tương đồng ~97–98% |

### Sản phẩm (cấu trúc nộp `<MA_DE_TAI>_<MA_TAC_PHAM>/`)
```text
CV09_AQPSVS_Q1/
├── 01_nguon/      han/ (PDF Hán), viet/ (PDF Việt)
├── 02_ocr_tho/    han/        – OCR Hán từng trang (bản cuối dùng cho các bước sau)
│                  han_gemini/ – OCR thô của Gemini (giữ để đối chiếu)
│                  han_before_punct/ – 6 trang trước khi khôi phục dấu câu
│                  viet/       – lớp chữ thô từng trang của PDF Việt
├── 03_text_sach/  han.txt, viet.txt
└── 04_dong_hang/  AQPSVS_Q1_parallel.tsv, AQPSVS_Q1_parallel.xlsx   (2 cột: Hán ⇄ Việt)
```

Gói theo định dạng PPOCRLabel (theo `QuyDinhDoAn_Han_QuocNgu`):
```text
An Quang Phap Su Van Sao - Q1/
├── ch/     198 trang Hán + Label.txt + fileState.txt (box từng cột dọc, phải → trái)
├── vi/     358 trang Việt + Label.txt + fileState.txt (box từng dòng, không lấy header/chú thích)
├── intro/  kệ, đề từ, tựa (Hán) và "Lời giãi bày" (Việt)
├── toc/    mục lục Việt
├── misc/   bìa, mục lục Hán, trang thông tin xuất bản
├── An Quang Phap Su Van Sao - Q1.pdf / _updated.pdf (ảnh đã tiền xử lý)
└── An Quang Phap Su Van Sao - Q1.csv / .xlsx   (img_id, sentence_id, ChuQN_txt)
```
Bản 4 cột có thêm chữ Hán (`img_id, sentence_id, ChuHan_txt, ChuQN_txt`) nằm ở `extras_q1/`.

Metadata trung gian ở `metadata/Q1/`: `anchor_map.json`, `viet_articles.json`, `han_articles.json`,
`ocr_sources.json` (nguồn OCR của từng trang), `ocr_han_log.json`, `punct_restore_log.json`,
`aligned_articles_cache.json`, `manual_alignment/` (ánh xạ dóng hàng 90 bài), `kiem_ke_nguon.md`.

---

## 2. Môi trường

- Windows 11 (64-bit), Python 3.12 (môi trường ảo `.venv`); không cần GPU.
- Thư viện cố định phiên bản trong `requirements.txt`:
  `google-genai==3.6.1, PyMuPDF==1.25.3, Pillow==11.1.0, numpy==2.2.3, openpyxl==3.1.5, pandas==2.2.3, opencv-python==4.11.0.86`.

```powershell
python -m venv .venv            # hoặc: uv venv --python 3.12 .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env          # rồi điền Gemini API key
```

---

## 3. Chạy pipeline

Mọi script mặc định đọc `configs/Q1.json` (đặt biến `BOOK_CONFIG` để chạy quyển khác).

| Bước | Lệnh | Đầu ra |
| :--- | :--- | :--- |
| 1. Kiểm kê, anchor map 90 bài | `python scripts/phase1_inventory_and_anchors.py` | `metadata/Q1/anchor_map.json`, `kiem_ke_nguon.md` |
| 2. Trích xuất, làm sạch bản Việt | `python scripts/phase2_extract_and_clean_viet.py` | `viet_articles.json`, `03_text_sach/viet.txt` |
| 3a. OCR Hán (Gemini) | `python scripts/phase3_ocr_han.py --pages "2,11-16,114-215"` | `02_ocr_tho/han/page_XXXX.txt` |
| 3b. Ghép nguồn OCR | `python scripts/merge_ocr_sources.py --verified-root ../OCR_FULL --verified-pages 17-113` | `02_ocr_tho/han/`, `ocr_sources.json` |
| 3c. Khôi phục dấu câu | `python scripts/restore_punctuation_han.py` | trang OCR mất dấu được chèn `。、` |
| 3d. Phân đoạn 90 bài Hán | `python scripts/phase3_clean_and_segment_han.py` | `han_articles.json`, `03_text_sach/han.txt` |
| 4. Dóng hàng (LLM) | `python scripts/phase4_align_and_export.py` | `aligned_articles_cache.json`, `04_dong_hang/*` |
| 4b. Hiệu đính dóng hàng | `python scripts/phase4b_manual_alignment.py apply` | cache + TSV/XLSX từ `manual_alignment/` |
| 5. Đóng gói PPOCRLabel | `python scripts/build_new_guideline_submission.py` | `An Quang Phap Su Van Sao - Q1/`, `extras_q1/` |

Ghi chú:
- `phase3_ocr_han.py` xoay vòng mọi key trong `.env`; tham số `--key-offset` để chạy song song, `--models` để đổi model.
- Bước 3b cần bản OCR đã hiệu đính tay của Quyển 1 (`OCR_FULL/page_NNN/clean.txt`, PaddleOCR-VL + đối chiếu ảnh) đặt ngoài repo.
- `phase4b_manual_alignment.py dump <gid>` in bài để rà soát; `save <gid> k1 k2 …` ghi ánh xạ mới.

---

## 4. Mô hình, prompt và các quyết định xử lý

**Bản Việt** – PyMuPDF đọc lớp chữ, chỉ lấy span cỡ chữ ≥ 12.5 (loại header, chú thích chân trang và số chú thích);
tiêu đề bài là dòng in đậm cỡ ≥ 14 bắt đầu bằng số thứ tự, dòng nối tiêu đề không thụt đầu dòng; chú thích in nghiêng
dưới tiêu đề (bản dịch tiểu chú Hán) được giữ làm nội dung để dóng hàng.

**OCR Hán** – Gemini (`gemini-3.6-flash`, dự phòng `gemini-3.8-flash`) qua `client.interactions.create`, ảnh 200 DPI đã
kéo giãn tương phản, 5 trang/lần, kiểm tra tự động số chữ, mật độ dấu `。`, lặp chuỗi. Prompt yêu cầu đọc cột dọc
phải → trái, giữ chữ dị thể, giữ dấu chấm câu, đặt tiểu tự hai hàng trong `（…）`, bỏ dòng bản tâm ngoài khung.

Nguồn OCR từng trang (`metadata/Q1/ocr_sources.json`):
- trang 17–113: bản đã hiệu đính tay (97 trang);
- trang 114–135, 161–185 và các trang intro: Gemini (55 trang);
- trang 136–160, 186–214: bản nháp PaddleOCR-VL chưa đối chiếu ảnh (54 trang) – Gemini hết hạn mức ngày;
- trang 215: `gemini-3.5-flash-lite`, dấu `。` bổ sung theo nhịp 4 chữ đúng như ảnh.

**Khôi phục dấu câu** – 6 trang (151–156) không có dấu câu được `gemini-3.5-flash-lite` chèn `。、`; kết quả chỉ được
nhận khi chuỗi chữ Hán (bỏ dấu) trùng 100% với bản gốc. Mệnh đề dài > 60 chữ được tách tiếp tại dấu `、`.

**Dóng hàng** – thuật toán điểm neo của pipeline chung: với mỗi câu Việt `V_j` xác định mệnh đề Hán bắt đầu `h_start`;
các mệnh đề Hán giữa hai điểm neo thuộc câu Việt trước (n–1), câu Việt cùng điểm neo được gộp (1–n); vế Hán luôn là
chuỗi con nguyên văn. Bản đầu do `gemini-3.5-flash-lite` lập (lưu ở `aligned_articles_cache_flashlite.json`, tự chấm
~66% đúng); bản cuối do Claude lập lại thủ công toàn bộ 90 bài (`manual_alignment/`), áp qua đúng hàm hậu xử lý
`mapping_to_pairs()` của Phase 4. Prompt Phase 4:
```text
Bạn là chuyên gia NLP ngữ liệu song ngữ Hán - Việt cổ. Nhiệm vụ: Dóng hàng ngữ liệu song ngữ cho Bài {gid}.
Với mỗi câu tiếng Việt [V_j], hãy xác định chỉ số mệnh đề Hán văn bắt đầu [H_k].
1. Mọi câu tiếng Việt từ [V1] đến [V_M] phải được phủ kín, tuần tự từ 1 đến M.
2. Với mỗi khối câu tiếng Việt [v_start, v_end], trả về "v": [v_start, v_end] và "h_start" (1-indexed).
3. Chuỗi "h_start" tăng dần; V1 luôn có "h_start": 1.
Chỉ trả về DUY NHẤT một mảng JSON hợp lệ: [{"v": [1, 1], "h_start": 1}, ...]
```

**Bounding box** – Hán: lưới 13 cột trong khung in, cắt sát vùng mực từng cột; Việt: tọa độ dòng từ lớp chữ PDF.

---

## 5. Hạn chế đã biết

- 54 trang Hán lấy từ bản nháp PaddleOCR-VL chưa đối chiếu ảnh; chữ Gemini có chỗ đã chuẩn hóa dị thể (`敎→教`).
- Cặp cuối bài 87 (trang 209) còn dính chuỗi chữ hằn mặt sau trang do OCR.
- Bài 85, 88 có bản Hán rối dấu câu nên ranh giới dóng hàng chỉ xấp xỉ; một số ô ở bài 31, 55, 56 gộp nhiều câu.
- Box cột Hán ở trang đầu bài và trang OCR nháp là xấp xỉ, cần kiểm tra lại trên PPOCRLabel.

# -*- coding: utf-8 -*-
"""
Phase 4b: Hiệu đính dóng hàng bằng ánh xạ điểm neo (h_start) do người/LLM khác (Claude) lập lại.

Giữ nguyên cấu trúc dóng hàng của pipeline chung:
- Đầu vào giống hệt Phase 4: mệnh đề Hán H (han_articles.json) và câu Việt V (viet_articles.json).
- Ánh xạ cho mỗi bài: metadata/<Qx>/manual_alignment/<gid>.json = {"h_start": [k_1, ..., k_M]}
  với k_j là chỉ số mệnh đề Hán (1-indexed) BẮT ĐẦU của câu Việt V_j (không giảm, k_1 = 1).
  Được chuyển thành đúng định dạng của Phase 4 [{"v": [j, j], "h_start": k_j}, ...] rồi đi qua
  hàm hậu xử lý tất định mapping_to_pairs() của Phase 4 (gộp câu Việt cùng h_start = dóng 1-n,
  các mệnh đề Hán không mở đầu câu Việt nào thuộc về câu trước = dóng n-1).
- Vế Hán luôn là chuỗi con liên tục nguyên văn; cache/TSV/XLSX xuất bằng chính hàm của Phase 4.

Lệnh:
  python scripts/phase4b_manual_alignment.py dump <gid>     # in bài dạng gọn để lập ánh xạ
  python scripts/phase4b_manual_alignment.py apply          # áp mọi ánh xạ đã có -> cache + TSV/XLSX + QA
"""
import os
import sys
import json

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import phase4_align_and_export as P4  # noqa: E402

MANUAL_DIR = os.path.join(os.path.dirname(P4.CACHE_JSON), "manual_alignment")


def load():
    han = json.load(open(P4.HAN_ARTICLES_JSON, encoding="utf-8"))
    vie = json.load(open(P4.VIET_ARTICLES_JSON, encoding="utf-8"))
    return han, vie


def short(s, head=12, tail=8):
    w = s.split()
    return s if len(w) <= head + tail + 4 else " ".join(w[:head]) + " … " + " ".join(w[-tail:])


def dump(gids):
    han, vie = load()
    for gid in gids:
        H, V = han[gid - 1]["clauses"], vie[gid - 1]["sentences"]
        print(f"##### BÀI {gid}: {han[gid - 1]['zh_title']} | {vie[gid - 1]['vi_title']} | H={len(H)} V={len(V)}")
        for i, c in enumerate(H, 1):
            print(f"H{i} {c}")
        for j, s in enumerate(V, 1):
            print(f"V{j} {short(s)}")


def save(gid, hs):
    han, vie = load()
    H, V = han[gid - 1]["clauses"], vie[gid - 1]["sentences"]
    assert len(hs) == len(V), f"Bài {gid}: {len(hs)} điểm neo != {len(V)} câu Việt"
    assert hs[0] == 1 and all(1 <= k <= len(H) for k in hs), f"Bài {gid}: điểm neo ngoài phạm vi 1..{len(H)}"
    bad = [i + 2 for i in range(len(hs) - 1) if hs[i] > hs[i + 1]]
    assert not bad, f"Bài {gid}: điểm neo giảm tại V{bad}"
    os.makedirs(MANUAL_DIR, exist_ok=True)
    with open(os.path.join(MANUAL_DIR, f"{gid}.json"), "w", encoding="utf-8") as fo:
        json.dump({"gid": gid, "aligner": "claude (hiệu đính thủ công)", "h_start": hs}, fo)
    print(f"Đã lưu ánh xạ Bài {gid} ({len(hs)} câu Việt, {len(set(hs))} khối).")


def apply_all():
    han, vie = load()
    cache = json.load(open(P4.CACHE_JSON, encoding="utf-8")) if os.path.exists(P4.CACHE_JSON) else {}
    done = []
    for gid in range(1, P4.N_ARTICLES + 1):
        f = os.path.join(MANUAL_DIR, f"{gid}.json")
        if not os.path.exists(f):
            continue
        H, V = han[gid - 1]["clauses"], vie[gid - 1]["sentences"]
        hs = json.load(open(f, encoding="utf-8"))["h_start"]
        assert len(hs) == len(V), f"Bài {gid}: {len(hs)} điểm neo != {len(V)} câu Việt"
        assert hs[0] == 1 and all(1 <= k <= len(H) for k in hs), f"Bài {gid}: điểm neo ngoài phạm vi"
        assert all(hs[i] <= hs[i + 1] for i in range(len(hs) - 1)), f"Bài {gid}: điểm neo giảm"
        mapping = [{"v": [j + 1, j + 1], "h_start": k} for j, k in enumerate(hs)]
        if len(V) == 1:
            pairs = [["".join(H), V[0]]]
        else:
            pairs = P4.mapping_to_pairs(gid, H, V, mapping, "claude-manual")
        cache[str(gid)] = pairs
        done.append(gid)
    with open(P4.CACHE_JSON, "w", encoding="utf-8") as fo:
        json.dump(cache, fo, ensure_ascii=False, indent=2)
    print(f"Đã áp ánh xạ hiệu đính cho {len(done)} bài: {done}")
    pairs = P4.build_full_pair_list(cache, han, vie)
    P4.export_tsv_and_xlsx(pairs)
    P4.run_qa(pairs)


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "dump":
        dump([int(x) for x in sys.argv[2:]])
    elif len(sys.argv) >= 2 and sys.argv[1] == "save":
        save(int(sys.argv[2]), [int(x) for x in " ".join(sys.argv[3:]).replace(",", " ").split()])
    elif len(sys.argv) >= 2 and sys.argv[1] == "apply":
        apply_all()
    else:
        print(__doc__)

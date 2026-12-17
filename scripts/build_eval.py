"""Generate the v2 golden set from the corpus so retrieval can be measured without ambiguity.

Each document has one unique product name and one fee, limit, income and duration value, so
a question phrased around that document or product has exactly one answer in the corpus.
Questions are stratified into six fact families (fee, limit, income, process, return,
dispute), half named by document id and half unnamed (named by product instead), plus 30
out-of-scope questions for refusal. The 80/20 split is deterministic by row position and is
still post-hoc: tuning may use the full set, so held-out is a sanity check.
"""

from __future__ import annotations

import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.rag.chunk import chunk_pages  # noqa: E402
from src.rag.ingest import read_corpus  # noqa: E402

CORPUS = ROOT / "data" / "corpus"
GOLDEN = ROOT / "eval" / "golden.jsonl"

FAMILIES = {
    "fee": {
        "kind": "amount",
        "cue": "Mức phí áp dụng cho",
        "pattern": r"Mức phí áp dụng cho (.+?) của .+? là ([\d.,]+) đồng mỗi lần",
    },
    "limit": {
        "kind": "amount",
        "cue": "Hạn mức tối đa",
        "pattern": r"Hạn mức tối đa của .+? là ([\d.,]+) đồng",
    },
    "income": {
        "kind": "amount",
        "cue": "thu nhập tối thiểu",
        "pattern": r"thu nhập tối thiểu ([\d.,]+) đồng/tháng",
    },
    "process": {
        "kind": "days",
        "cue": "Thời gian xử lý tối đa",
        "pattern": r"Thời gian xử lý tối đa là (\d+) ngày",
    },
    "return": {
        "kind": "days",
        "cue": "bị trả lại trong",
        "pattern": r"bị trả lại trong (\d+) ngày",
    },
    "dispute": {
        "kind": "days",
        "cue": "thông báo trong",
        "pattern": r"thông báo trong (\d+) ngày",
    },
}

UNANSWERABLE = [
    "Lãi suất tiết kiệm kỳ hạn 13 tháng tại chi nhánh Đà Nẵng là bao nhiêu?",
    "Ngân hàng có hỗ trợ mở thẻ tại sân bay Tân Sơn Nhất không?",
    "Phí chuyển tiền sang ngân hàng ở Singapore là bao nhiêu?",
    "Hạn mức rút tiền tại ATM ở Nhật Bản là bao nhiêu?",
    "Thời gian hoàn tiền khi huỷ vé máy bay là bao lâu?",
    "Có ưu đãi nào cho sinh viên dưới 18 tuổi không?",
    "Lãi suất vay mua ô tô điện là bao nhiêu?",
    "Ngân hàng có chi nhánh ở Melbourne không?",
    "Phí quản lý tài khoản ngoại tệ EUR là bao nhiêu?",
    "Hạn mức thấu chi cho doanh nghiệp vừa và nhỏ là bao nhiêu?",
    "Tỷ giá USD/VND hôm nay là bao nhiêu?",
    "Ngân hàng có bảo hiểm nhân thọ liên kết đầu tư không?",
    "Phí phạt trả nợ trước hạn của khoản vay mua nhà là bao nhiêu?",
    "Chi nhánh nào mở cửa vào Chủ nhật?",
    "Có hỗ trợ mở tài khoản cho người nước ngoài không?",
    "Phí đổi ngoại tệ tại quầy giao dịch ở Phú Quốc là bao nhiêu?",
    "Hạn mức giao dịch QR tại cửa hàng tiện lợi là bao nhiêu?",
    "Thời gian xử lý hồ sơ vay mua xe máy là bao nhiêu ngày?",
    "Lãi suất thẻ tín dụng tại thị trường Campuchia là bao nhiêu?",
    "Ngân hàng có ứng dụng cho đồng hồ thông minh không?",
    "Phí gửi xe tại chi nhánh Hải Phòng là bao nhiêu?",
    "Hạn mức rút tiền mặt tại quầy ở Hà Nội là bao nhiêu?",
    "Có chương trình khuyến mãi nào cho du học sinh Nhật Bản không?",
    "Thời gian hoàn tất thủ tục đóng tài khoản là bao nhiêu ngày?",
    "Phí chuyển khoản quốc tế đến Brazil là bao nhiêu?",
    "Ngân hàng có hỗ trợ thanh toán hoá đơn tiền điện không?",
    "Lãi suất tiền gửi có kỳ hạn 18 tháng bằng vàng là bao nhiêu?",
    "Hạn mức vay tín chấp cho nhân viên y tế là bao nhiêu?",
    "Phí cấp lại thẻ khi làm mất tại Đà Lạt là bao nhiêu?",
    "Có dịch vụ két sắt cho khách hàng cá nhân không?",
]


def questions_for(family: str, doc_id: str, product: str, section: str) -> tuple[str, str]:
    """Return (named question, unnamed question) for one fact family."""
    pl = product.lower()
    named = {
        "fee": f"Theo {doc_id}, mức phí áp dụng cho {section} là bao nhiêu?",
        "limit": f"Theo {doc_id}, hạn mức tối đa là bao nhiêu?",
        "income": f"Theo {doc_id}, khách hàng cần thu nhập tối thiểu bao nhiêu mỗi tháng?",
        "process": f"Theo {doc_id}, thời gian xử lý tối đa là bao nhiêu ngày?",
        "return": f"Theo {doc_id}, thiếu giấy tờ thì yêu cầu bị trả lại trong bao nhiêu ngày?",
        "dispute": (
            f"Theo {doc_id}, khách hàng phải thông báo tranh chấp trong bao nhiêu ngày?"
        ),
    }[family]
    unnamed = {
        "fee": f"Mức phí áp dụng cho {section} của {pl} là bao nhiêu?",
        "limit": f"Hạn mức tối đa của {pl} là bao nhiêu?",
        "income": f"Đối với {pl}, khách hàng cần thu nhập tối thiểu bao nhiêu mỗi tháng?",
        "process": f"Thời gian xử lý tối đa của {pl} là bao nhiêu ngày?",
        "return": f"Đối với {pl}, thiếu giấy tờ thì yêu cầu bị trả lại trong bao nhiêu ngày?",
        "dispute": f"Đối với {pl}, khách hàng phải thông báo tranh chấp trong bao nhiêu ngày?",
    }[family]
    return named, unnamed


def _fact_regex(kind: str, hint: str) -> re.Pattern[str]:
    if kind == "days":
        return re.compile(rf"(?<!\d){re.escape(hint)}\s*ngày")
    return re.compile(rf"(?<![\d.,]){re.escape(hint)}\s*đồng")


def main() -> None:
    rng = random.Random(23)
    pages = read_corpus(CORPUS)
    manifest = json.loads((CORPUS / "manifest.json").read_text(encoding="utf-8"))
    products = {item["doc_id"]: item["product"] for item in manifest}

    by_doc: dict[str, str] = {}
    for page in pages:
        by_doc[page.doc_id] = (by_doc.get(page.doc_id, "") + " " + page.text).strip()
    by_doc = {doc_id: re.sub(r"\s+", " ", text) for doc_id, text in by_doc.items()}

    chunks = chunk_pages(pages, strategy="heading", size=600, overlap=80)

    def gold_for(row: dict, cue: str, kind: str, hint: str) -> list[str]:
        pattern = _fact_regex(kind, hint)
        return [
            chunk.chunk_id
            for chunk in chunks
            if chunk.doc_id == row["doc_id"] and cue in chunk.text and pattern.search(chunk.text)
        ]

    candidates: dict[str, list[dict]] = {family: [] for family in FAMILIES}
    for doc_id in sorted(by_doc):
        if doc_id == "POL-999":
            continue
        product = products[doc_id]
        text = by_doc[doc_id]
        for family, spec in FAMILIES.items():
            matches = re.findall(spec["pattern"], text)
            if not matches:
                continue
            first = matches[0]
            if family == "fee":
                section, value = first[0].strip(), first[1]
            else:
                section, value = "", first
            if len({m if isinstance(m, str) else m[-1] for m in matches}) != 1:
                raise SystemExit(f"template values are not unique in {doc_id} {family}: {matches}")
            row_base = {
                "doc_id": doc_id,
                "type": spec["kind"],
                "family": family,
                "answer_hint": value,
                "section": section,
            }
            cue = spec["cue"]
            if not gold_for(row_base, cue, spec["kind"], value):
                continue
            candidates[family].append(row_base | {"product": product, "section": section})

    rows: list[dict] = []
    for family, spec in FAMILIES.items():
        pool = candidates[family]
        rng.shuffle(pool)
        chosen = pool[:20]
        if len(chosen) < 20:
            raise SystemExit(f"only {len(chosen)} {family} candidates; need 20")
        for index, base in enumerate(chosen):
            named = index % 2 == 0
            named_q, unnamed_q = questions_for(
                family, base["doc_id"], base["product"], base["section"] or ""
            )
            row = {
                "question": named_q if named else unnamed_q,
                "gold": gold_for(base, spec["cue"], spec["kind"], base["answer_hint"]),
                "type": spec["kind"],
                "family": family,
                "subset": "named-doc" if named else "unnamed",
                "doc_id": base["doc_id"],
                "product": base["product"],
                "answer_hint": base["answer_hint"],
                "section": base["section"],
            }
            rows.append(row)

    for question in UNANSWERABLE:
        rows.append(
            {
                "question": question,
                "gold": [],
                "type": "unanswerable",
                "family": "unanswerable",
                "subset": "unanswerable",
                "doc_id": "",
                "product": "",
                "answer_hint": "",
                "section": "",
            }
        )

    rng.shuffle(rows)
    for index, row in enumerate(rows):
        row["split"] = "held-out" if index % 5 == 0 else "dev"

    GOLDEN.parent.mkdir(parents=True, exist_ok=True)
    with GOLDEN.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    print(f"wrote {len(rows)} questions to {GOLDEN}")
    print(
        f"chunks={len(chunks)} answerable={sum(1 for r in rows if r['gold'])} "
        f"named={sum(1 for r in rows if r['subset'] == 'named-doc')} "
        f"unnamed={sum(1 for r in rows if r['subset'] == 'unnamed')}"
    )


if __name__ == "__main__":
    main()

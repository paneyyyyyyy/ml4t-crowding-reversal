"""Export the speaker notes of the final deck as a standalone 逐字稿 (Markdown).

    python midterm_crowding_reversal/v3/slides/export_script.py
"""
import re
import zipfile
from pathlib import Path

FINAL = Path(__file__).resolve().parents[2] / "report" / "final"
DECK = FINAL / "Group7_ML4T_Final_Presentation.pptx"
OUT = FINAL / "Group7_ML4T_Final_Presentation_逐字稿.md"


def texts(xml: str) -> list[str]:
    return [re.sub(r"<[^>]+>", "", p).replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"').replace("&apos;", "'")
            for p in re.findall(r"<a:p>.*?</a:p>", xml, flags=re.S)]


def main():
    z = zipfile.ZipFile(DECK)
    n = len([f for f in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", f)])
    lines = ["# Group 7 期末簡報逐字稿", "", "10 分鐘報告，共 12 頁，每頁約 50 秒。內容和 PPTX 每頁的講者備註相同。", ""]
    for i in range(1, n + 1):
        slide = [t for t in texts(z.read(f"ppt/slides/slide{i}.xml").decode()) if t.strip()]
        title = next((t for t in slide[1:3] if len(t) > 12), slide[0] if slide else "")
        rel = z.read(f"ppt/slides/_rels/slide{i}.xml.rels").decode()
        m = re.search(r'Target="\.\./notesSlides/(notesSlide\d+\.xml)"', rel)
        notes = " ".join(t for t in texts(z.read(f"ppt/notesSlides/{m.group(1)}").decode()) if t.strip() and not t.strip().isdigit()) if m else ""
        lines += [f"## 第 {i} 頁：{title}", "", notes, ""]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(OUT)


if __name__ == "__main__":
    main()

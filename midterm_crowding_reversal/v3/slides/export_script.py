"""Export the English speaker script of the final deck (same text as the PPTX speaker notes).

    python midterm_crowding_reversal/v3/slides/export_script.py
The Chinese version of the script is in the handout PDF (Group7_ML4T_Final_簡報中文講解.pdf).
"""
import json
import re
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
FINAL = HERE.parents[2] / "finaldocs"
DECK = FINAL / "Group7_ML4T_Final_Presentation.pptx"
OUT = FINAL / "Group7_ML4T_Final_Presentation_Script_EN.md"


def main():
    en = json.loads((HERE / "script.json").read_text(encoding="utf-8"))["en"]
    z = zipfile.ZipFile(DECK)
    lines = ["# Group 7 final presentation: speaker script", "",
             "10 minutes, 12 slides, about 50 seconds per slide. Same text as the speaker notes in the PPTX.", ""]
    for i, text in enumerate(en, 1):
        xml = z.read(f"ppt/slides/slide{i}.xml").decode()
        runs = ["".join(re.findall(r"<a:t>([^<]*)</a:t>", p)) for p in re.findall(r"<a:p>.*?</a:p>", xml, flags=re.S)]
        runs = [r.replace("&amp;", "&") for r in runs if r.strip()]
        title = next((r for r in runs[1:3] if len(r) > 12), runs[0])
        words = len(text.split())
        lines += [f"## Slide {i}: {title}", "", text, "", f"*{words} words, about {round(words / 150 * 60)} seconds*", ""]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(OUT)


if __name__ == "__main__":
    main()

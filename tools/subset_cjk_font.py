import sys
from pathlib import Path

from fontTools import subset

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from generator.crosscut import SCRIPT_TEXT

TARGET = ROOT / "fonts" / "NotoSansSC-Subset.ttf"


def main() -> None:
    source = Path(sys.argv[1])
    characters = set("".join(SCRIPT_TEXT["cjk"])) | {chr(code) for code in range(0x20, 0x7F)} | set("，。、：；！？（）")
    options = subset.Options()
    options.name_IDs = ["*"]
    options.name_legacy = True
    options.layout_features = ["*"]
    font = subset.load_font(str(source), options)
    subsetter = subset.Subsetter(options)
    subsetter.populate(text="".join(sorted(characters)))
    subsetter.subset(font)
    subset.save_font(font, str(TARGET), options)
    print(f"wrote {TARGET.relative_to(ROOT)} with {len(characters)} characters")


if __name__ == "__main__":
    main()

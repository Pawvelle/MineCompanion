"""Report nonblank, non-comment lines of hand-written Python and JavaScript."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def count(path: Path) -> int:
    return sum(
        bool(line.strip()) and not line.lstrip().startswith(("#", "//"))
        for line in path.read_text(encoding="utf-8").splitlines()
    )


def main() -> None:
    python = sum(map(count, [ROOT / "main.py", *(ROOT / "companion").rglob("*.py")]))
    javascript = sum(map(count, (ROOT / "bridge").glob("*.js")))
    supporting = sum(
        map(count, [*(ROOT / "tests").rglob("*.py"), *(ROOT / "scripts").glob("*.py")])
    )
    for label, total in (("生产源码", python), ("全部源码（含脚本和测试）", python + supporting)):
        print(
            f"{label} Python {total} 行，JavaScript {javascript} 行，"
            f"Python 占比 {total / (total + javascript):.2%}"
        )


if __name__ == "__main__":
    main()

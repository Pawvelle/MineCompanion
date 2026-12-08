"""Report nonblank, non-comment lines of hand-written Python and JavaScript."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def count(path: Path) -> int:
    return sum(
        bool(line.strip()) and not line.lstrip().startswith(("#", "//"))
        for line in path.read_text(encoding="utf-8").splitlines()
    )


def main() -> None:
    python = sum(
        map(
            count,
            [
                ROOT / "main.py",
                *(ROOT / "companion").rglob("*.py"),
                *(ROOT / "desktop").rglob("*.py"),
            ],
        )
    )
    javascript = sum(
        map(count, [*(ROOT / "bridge").glob("*.js"), *(ROOT / "bridge/actions").rglob("*.js")])
    )
    supporting = sum(
        map(count, [*(ROOT / "tests").rglob("*.py"), *(ROOT / "scripts").glob("*.py")])
    )
    js_tests = sum(map(count, (ROOT / "tests/node").glob("*.cjs")))
    for label, total, js_total in (
        ("生产源码", python, javascript),
        ("全部源码（含脚本和测试）", python + supporting, javascript + js_tests),
    ):
        print(
            f"{label} Python {total} 行，JavaScript {js_total} 行，"
            f"Python 占比 {total / (total + js_total):.2%}"
        )


if __name__ == "__main__":
    main()

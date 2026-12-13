import subprocess

from scripts.check_paths import allowed, changed_paths


def test_complete_pr_diff_tracks_renames_deletions_and_committed_changes(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    def git(*args):
        return subprocess.check_output(["git", *args], text=True).strip()

    git("init", "-q")
    git("config", "user.email", "test@example.com")
    git("config", "user.name", "Path test")
    (tmp_path / "companion").mkdir()
    (tmp_path / "desktop").mkdir()
    (tmp_path / "companion" / "example.py").write_text("old\n")
    (tmp_path / "desktop" / "old.py").write_text("remove\n")
    git("add", ".")
    git("commit", "-qm", "base")
    base = git("rev-parse", "HEAD")
    git("mv", "companion/example.py", "desktop/renamed.py")
    git("rm", "desktop/old.py")
    (tmp_path / "desktop" / "new.py").write_text("new\n")
    git("add", ".")
    git("commit", "-qm", "changes")
    assert changed_paths(base, "HEAD") == {
        "companion/example.py",
        "desktop/renamed.py",
        "desktop/old.py",
        "desktop/new.py",
    }
    assert not allowed("frontend", "companion/example.py")
    assert not allowed("integration", "bridge/actions/index.js")
    assert allowed("frontend", "tests/test_frontend_window.py")

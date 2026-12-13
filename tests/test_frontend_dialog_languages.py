"""Bilingual Qt dialogs. Synthetic sites and Mock Codex only, no network or game."""

from concurrent.futures import Future

import pytest


@pytest.fixture
def dialog_ui(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("MINECOMPANION_HOME", str(tmp_path))
    monkeypatch.setenv("MINECOMPANION_NO_KEYRING", "1")
    qt = pytest.importorskip("PySide6.QtWidgets")
    from desktop import appearance, i18n

    original = "en" if i18n.is_english() else "zh"
    app = qt.QApplication.instance() or qt.QApplication([])
    parent = qt.QWidget()
    parent.setStyleSheet(appearance.stylesheet(False))
    i18n.set_language("en")
    try:
        yield app, parent
    finally:
        for box in parent.findChildren(qt.QDialog):
            box.reject()
        parent.close()
        parent.deleteLater()
        app.processEvents()
        i18n.set_language(original)


def test_english_site_filter_and_consent_preserve_values(dialog_ui):
    from test_frontend_architect_site import sample

    from desktop.architect_records import ApprovalDialog, method_label
    from desktop.architect_site import SiteDialog, heightmap

    app, parent = dialog_ui
    project = sample(rotations=(270,))
    site = SiteDialog(parent, project, heightmap(project.survey, project.choices))
    site.show()
    app.processEvents()
    assert site.rotation.currentText() == "West 270°"
    assert not site.preferences() and "separate approval" in site.hint.text()
    site.rotation.setCurrentIndex(2)
    assert site.preferences() == {"rotations": (90,)}
    assert site.apply.text() == "Survey again"
    site.reject()
    assert method_label("蓝图导入 · Java NBT / 4786") == "Imported blueprint · Java NBT / 4786"
    for rollback, action in [(False, "Approve build"), (True, "Approve rollback")]:
        box = ApprovalDialog(parent, project, rollback)
        box.show()
        app.processEvents()
        assert box.approve.text() == action
        assert not box.approve.isEnabled() and not box.approve.isDefault()
        assert project.plan.key[:12] in box.fields[-1].text()
        assert "270°" in box.fields[-2].text()
        assert all(label.height() >= label.heightForWidth(label.width()) for label in box.fields)
        box.accept()
        assert box.isVisible()
        box.reject()


def test_api_caption_is_not_a_provider_id_or_a_budget(dialog_ui):
    from desktop.architect_settings import DEFAULTS, ModelDialog, _probe_result

    app, parent = dialog_ui
    dialog = ModelDialog(parent, None, dict(DEFAULTS, budget_usd=0.12))
    dialog.show()
    app.processEvents()
    assert dialog.provider.currentText() == "DeepSeek"
    assert dialog.provider.currentData() == "deepseek"
    assert not dialog.protocol.isVisible() and dialog.prices["budget_usd"].isVisible()
    dialog.key.setText("mock")
    dialog.provider.setCurrentIndex(dialog.provider.findData("openai_compatible"))
    assert not dialog.key.text() and not dialog.base.text()
    assert dialog.prices["budget_usd"].value() == 0
    dialog.advanced.click()
    assert dialog.protocol.currentData() == "responses"
    assert dialog.effort.currentData() == "none"
    result = _probe_result(
        "mock-model。当前模型支持文字，未确认图片支持。推理等级 未知。未验证工具和结构化输出。"
    )
    assert result.startswith("mock-model") and "Image support unconfirmed" in result


def test_mock_codex_localized_effort_preserves_official_value(dialog_ui, monkeypatch):
    from desktop import architect_codex as codex
    from desktop.i18n import set_language

    class MockWorker:
        def submit(self, callback, path, action, *_args):
            assert callback == codex.status_for and action == "status"
            reply = Future()
            reply.set_result(
                {
                    "version": "Mock",
                    "logged_in": True,
                    "models": [{"id": "mock-model", "efforts": ["low", "high"], "default": "low"}],
                }
            )
            return reply

    app, parent = dialog_ui
    monkeypatch.setattr(codex, "find_codex", lambda: None)
    for lang, effort in [("en", "High"), ("zh", "高")]:
        set_language(lang)
        settings = dict(codex.DEFAULT, effort="high", model="mock-model")
        box = codex.CodexDialog(parent, MockWorker(), settings)
        box.show()
        box.check()
        app.processEvents()
        assert not box.path.isVisible() and not box.effort.isVisible()
        box.advanced.click()
        assert box.path.isVisible() and box.effort.currentText() == effort
        box.save.click()
        assert codex.preferences()["effort"] == "high"


def test_mock_codex_timeout_details_only_in_advanced_settings(dialog_ui, monkeypatch):
    from desktop import architect_codex as codex

    class MockWorker:
        def submit(self, callback, path, action, *_args):
            assert callback == codex.status_for and action == "status"
            reply = Future()
            reply.set_exception(codex.CodexError("timeout", "Codex 超时（account/read）"))
            return reply

    app, parent = dialog_ui
    monkeypatch.setattr(codex, "find_codex", lambda: None)
    box = codex.CodexDialog(parent, MockWorker(), codex.DEFAULT.copy())
    box.show()
    box.check()
    app.processEvents()
    assert "timed out" in box.note.text() and "account/read" not in box.note.text()
    assert not box.diagnostic.isVisible() and not box.save.isEnabled()
    box.advanced.click()
    assert box.diagnostic.isVisible() and "account/read" in box.diagnostic.text()
    box.advanced.click()
    assert not box.diagnostic.isVisible()
    box.reject()

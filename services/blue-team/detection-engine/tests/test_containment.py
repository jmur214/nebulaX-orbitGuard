"""Blue auto-containment decision: which alerts trigger a block."""
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def _load_main(monkeypatch, posts):
    """Import the service module with requests.post captured into `posts`."""
    import importlib
    import main as sentinel
    importlib.reload(sentinel)
    monkeypatch.setattr(sentinel.requests, "post",
                        lambda url, **kw: posts.append((url, kw)) or types.SimpleNamespace(status_code=200))
    return sentinel


def _alert(sentinel, severity, ip):
    from rules import Alert
    return Alert(rule_id="BF-001", severity=severity, title="t", description="d",
                 mitre_attack_id="T1110", related_ip=ip, asset=None, evidence_ids=["e1"])


def test_high_severity_with_ip_is_contained(monkeypatch):
    posts = []
    s = _load_main(monkeypatch, posts)
    s.contain(_alert(s, "HIGH", "172.18.0.9"))
    assert any("/defense/block" in url for url, _ in posts)


def test_low_severity_is_not_contained(monkeypatch):
    posts = []
    s = _load_main(monkeypatch, posts)
    s.contain(_alert(s, "LOW", "172.18.0.9"))
    assert not posts


def test_no_ip_is_not_contained(monkeypatch):
    posts = []
    s = _load_main(monkeypatch, posts)
    s.contain(_alert(s, "CRITICAL", None))
    assert not posts


def test_auto_contain_can_be_disabled(monkeypatch):
    monkeypatch.setenv("AUTO_CONTAIN", "false")
    posts = []
    s = _load_main(monkeypatch, posts)
    s.contain(_alert(s, "CRITICAL", "172.18.0.9"))
    assert not posts

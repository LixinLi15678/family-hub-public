from types import SimpleNamespace

import pytest
from pydantic import SecretStr

from app.services import mail_todo_service


class FakeImap:
    def __init__(self, host, port, timeout=25, *, select_status="OK", selected_state="SELECTED"):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.select_status = select_status
        self.selected_state = selected_state
        self.state = "NONAUTH"
        self.calls = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def login(self, email, password):
        self.calls.append(("login", email, password))
        self.state = "AUTH"
        return "OK", [b"authenticated"]

    def _simple_command(self, command, args):
        self.calls.append(("simple_command", command, args, self.state))
        return "OK", [b"ID completed"]

    def select(self, mailbox="INBOX", readonly=False):
        self.calls.append(("select", mailbox, readonly))
        if self.select_status == "OK":
            self.state = self.selected_state
            return "OK", [b"0"]
        return self.select_status, [b"select failed"]

    def uid(self, command, *args):
        self.calls.append(("uid", command, args, self.state))
        if command.lower() == "search":
            return "OK", [b""]
        return "OK", []

    def close(self):
        self.calls.append(("close",))
        return "OK", [b"closed"]


def _account(unread_only=True):
    return SimpleNamespace(
        email="leo@example.com",
        imap_host="imap.example.com",
        imap_port=993,
        unread_only=unread_only,
    )


def test_fetch_candidates_selects_inbox_before_uid_search(monkeypatch):
    fake_instances = []

    def fake_factory(host, port, timeout=25):
        fake = FakeImap(host, port, timeout)
        fake_instances.append(fake)
        return fake

    monkeypatch.setattr(mail_todo_service.imaplib, "IMAP4_SSL", fake_factory)

    candidates = mail_todo_service._fetch_candidates_sync(_account(), "secret", limit=1)

    assert candidates == []
    assert fake_instances[0].calls[0] == ("login", "leo@example.com", "secret")
    assert fake_instances[0].calls[1][0] == "simple_command"
    assert fake_instances[0].calls[1][1] == "ID"
    assert fake_instances[0].calls[2] == ("select", "INBOX", True)
    assert fake_instances[0].calls[3][0] == "uid"
    assert fake_instances[0].calls[3][1] == "search"
    assert fake_instances[0].calls[3][3] == "SELECTED"


def test_fetch_candidates_fails_before_search_when_inbox_not_selected(monkeypatch):
    fake_instances = []

    def fake_factory(host, port, timeout=25):
        fake = FakeImap(host, port, timeout, select_status="NO", selected_state="AUTH")
        fake_instances.append(fake)
        return fake

    monkeypatch.setattr(mail_todo_service.imaplib, "IMAP4_SSL", fake_factory)

    with pytest.raises(RuntimeError, match="IMAP 选择收件箱失败"):
        mail_todo_service._fetch_candidates_sync(_account(), "secret", limit=1)

    assert not any(call[0] == "uid" for call in fake_instances[0].calls)


def test_secret_value_supports_plain_string_and_secretstr():
    assert mail_todo_service._secret_value("plain-key") == "plain-key"
    assert mail_todo_service._secret_value(SecretStr("secret-key")) == "secret-key"
    assert mail_todo_service._secret_value("") == ""


def test_mail_sync_bounds_config_values():
    assert mail_todo_service._bounded_positive_int("5", 20, maximum=20) == 5
    assert mail_todo_service._bounded_positive_int("999", 20, maximum=20) == 20
    assert mail_todo_service._bounded_positive_int("bad", 5) == 5
    assert mail_todo_service._bounded_positive_int("2", 100, minimum=5, maximum=500) == 5
    assert mail_todo_service._bounded_positive_float("8.5", 30.0, maximum=30.0) == 8.5
    assert mail_todo_service._bounded_positive_float("999", 30.0, maximum=30.0) == 30.0
    assert mail_todo_service._bounded_positive_float("bad", 8.0) == 8.0


def test_fetch_candidates_fails_if_server_stays_authenticated_after_select(monkeypatch):
    fake_instances = []

    def fake_factory(host, port, timeout=25):
        fake = FakeImap(host, port, timeout, select_status="OK", selected_state="AUTH")
        fake_instances.append(fake)
        return fake

    monkeypatch.setattr(mail_todo_service.imaplib, "IMAP4_SSL", fake_factory)

    with pytest.raises(RuntimeError, match="IMAP 未进入已选中邮箱状态"):
        mail_todo_service._fetch_candidates_sync(_account(), "secret", limit=1)

    assert not any(call[0] == "uid" for call in fake_instances[0].calls)

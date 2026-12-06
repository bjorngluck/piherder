"""Stricter command-audit redaction. Still a heuristic."""
from __future__ import annotations

from app.services.console_audit import (
    SessionRecorder,
    expects_secret_line,
    redact_secrets,
)


def test_assignment_flag_url_and_user_values_are_masked():
    text = redact_secrets(
        "export TOKEN=hunter2 curl --password hunter2 "
        "--api-key=hunter2 https://user:hunter2@example.com -u user:hunter2"
    )
    assert "hunter2" not in text
    assert "TOKEN=[redacted]" in text
    assert "--password [redacted]" in text
    assert "--api-key=[redacted]" in text
    assert "https://user:[redacted]@example.com" in text
    assert "-u user:[redacted]" in text


def test_glued_client_passwords_and_sudo_pipe_are_masked():
    mysql = redact_secrets("mysql -phunter2 -h host-a.example.com")
    redis = redact_secrets("redis-cli -ahunter2")
    piped = redact_secrets("echo hunter2 | sudo -S id")
    assert "hunter2" not in mysql
    assert "hunter2" not in redis
    assert "hunter2" not in piped
    assert "-p[redacted]" in mysql
    assert "-h host-a.example.com" in mysql
    assert "-a[redacted]" in redis
    assert "echo [redacted] | sudo -S id" == piped


def test_ordinary_commands_stay():
    line = "ls -la /srv/app && PORT=80 echo hello"
    assert redact_secrets(line) == line
    assert expects_secret_line("ls -la") is False
    assert expects_secret_line("read PASS") is False
    assert expects_secret_line("sudo id") is False
    assert expects_secret_line("read -s PASS") is True
    assert expects_secret_line("read -rsp VAR") is True
    assert expects_secret_line("sudo -S id") is True
    assert expects_secret_line("sudo --stdin id") is True


def _lines(chunks: list[bytes]) -> list[dict]:
    rec = SessionRecorder()
    for chunk in chunks:
        rec.feed_stdin(chunk)
    return rec.events()


def test_next_line_after_read_s_and_sudo_s_is_redacted():
    read_s = _lines([b"read -s PASS\n", b"hunter2\n", b"echo ok\n"])
    assert read_s[0]["text"] == "read -s PASS"
    assert read_s[1]["text"] == "[redacted]"
    assert read_s[1]["reason"] == "secret_input"
    assert read_s[2]["text"] == "echo ok"
    assert "hunter2" not in read_s[2]["text"]

    sudo = _lines([b"sudo -S id\n", b"hunter2\n"])
    assert sudo[0]["text"] == "sudo -S id"
    assert sudo[1]["text"] == "[redacted]"
    assert sudo[1]["reason"] == "secret_input"


def test_password_prompt_still_redacts_the_typed_line():
    rec = SessionRecorder()
    rec.feed_stdout(b"[sudo] password for user: ")
    rec.feed_stdin(b"hunter2\n")
    events = rec.events()
    assert events[0]["text"] == "[redacted]"
    assert events[0]["reason"] == "password_prompt"
    assert "hunter2" not in rec.dumps()


def test_argument_on_the_command_line_is_redacted_in_the_event():
    events = _lines([b"mysql -phunter2 -h host-a.example.com\n"])
    assert "hunter2" not in events[0]["text"]
    assert "-p[redacted]" in events[0]["text"]
    assert "host-a.example.com" in events[0]["text"]

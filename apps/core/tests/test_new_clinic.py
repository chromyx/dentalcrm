"""3.1: new_clinic makes new keys and a filled-in checklist, never prints a secret, never overwrites."""

import pytest
from cryptography.fernet import Fernet
from django.core.management import CommandError, call_command


def test_new_clinic_writes_keys_and_checklist_once(tmp_path, capsys):
    call_command("new_clinic", "Smile Dent", domain="crm.smile.al", owner="arben", folder=str(tmp_path))
    env = dict(line.split("=", 1) for line in (tmp_path / "smile-dent.env").read_text().splitlines())
    Fernet(env["BACKUP_ENCRYPTION_KEY"].encode())  # a valid backup key
    assert env["DJANGO_ALLOWED_HOSTS"] == "crm.smile.al" and env["PRIVATE_STORAGE_BUCKET"] == "smile-dent-private"
    assert len(env["DJANGO_SECRET_KEY"]) >= 50 and env["DJANGO_ADMIN_USERNAME"] == "arben"
    out = capsys.readouterr().out
    assert env["DJANGO_SECRET_KEY"] not in out and env["BACKUP_ENCRYPTION_KEY"] not in out
    assert len(env["KARTELA_CONTROL_KEY"]) >= 40 and env["KARTELA_CONTROL_KEY"] not in out  # 5.2/5.3 control page
    checklist = (tmp_path / "smile-dent.md").read_text()
    assert "smile-dent-backups" in checklist and "Kartela clinics" in checklist
    call_command("new_clinic", "demo", domain="demo.kartela.al", demo=True, folder=str(tmp_path))
    assert "DEMO_SITE=true" in (tmp_path / "demo.env").read_text()
    call_command("new_clinic", "Dream", folder=str(tmp_path))  # no domain: <short name>.kartela.al
    assert "DJANGO_CSRF_TRUSTED_ORIGINS=https://dream.kartela.al" in (tmp_path / "dream.env").read_text()
    with pytest.raises(CommandError):  # the keys may already be in use: never overwritten
        call_command("new_clinic", "smile-dent", domain="crm.smile.al", folder=str(tmp_path))

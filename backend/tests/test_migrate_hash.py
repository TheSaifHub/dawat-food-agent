"""migrate.py hashes migration files without their line endings (D-081 addendum): the ledgers hold the LF hashes."""

import hashlib
import importlib.util
from pathlib import Path

DB = Path(__file__).resolve().parents[1] / "db"


def load():
    spec = importlib.util.spec_from_file_location("migrate_under_test", DB / "migrate.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_crlf_and_lf_files_get_the_same_hash(tmp_path, monkeypatch):
    mod = load()
    sql = "create table a (x int);\nselect 1;\n"
    (tmp_path / "0001_a.sql").write_bytes(sql.encode())
    lf = mod.local_migrations.__globals__["MIGRATIONS"]
    monkeypatch.setitem(mod.local_migrations.__globals__, "MIGRATIONS", tmp_path)
    h_lf = mod.local_migrations()[0][2]
    (tmp_path / "0001_a.sql").write_bytes(sql.replace("\n", "\r\n").encode())
    h_crlf = mod.local_migrations()[0][2]
    assert h_lf == h_crlf == hashlib.sha256(sql.encode()).hexdigest()
    assert lf != tmp_path


def test_a_real_edit_still_changes_the_hash(tmp_path, monkeypatch):
    mod = load()
    monkeypatch.setitem(mod.local_migrations.__globals__, "MIGRATIONS", tmp_path)
    (tmp_path / "0001_a.sql").write_bytes(b"select 1;\n")
    a = mod.local_migrations()[0][2]
    (tmp_path / "0001_a.sql").write_bytes(b"select 2;\n")
    assert mod.local_migrations()[0][2] != a

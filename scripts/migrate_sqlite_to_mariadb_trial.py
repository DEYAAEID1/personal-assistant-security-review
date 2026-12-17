#!/usr/bin/env python3
"""Isolated, repeatable SQLite -> MariaDB trial copy. Runtime remains on SQLite."""
from __future__ import annotations
import hashlib, json, re, sqlite3, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from personal_assistant.mariadb import mariadb_connection

PREFIX = "migtrial_"
ORDER = ["goals", "messages", "assistant_conversations", "bridge_sessions",
 "approval_requests", "audit_events", "chunks", "embeddings", "facts", "logs",
 "memory", "personal_memory", "personal_memory_meta", "permission_grants",
 "preferences", "schema_migrations", "settings", "tool_registry",
 "assistant_messages", "bridge_messages", "tasks", "personal_memory_audit",
 "training_examples"]

def qi(name):
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
        raise ValueError("Unsafe identifier: " + name)
    return chr(96) + name + chr(96)

def ddl_for(sql, table):
    out = re.sub(r"^CREATE TABLE\s+(?:IF NOT EXISTS\s+)?[A-Za-z_][A-Za-z0-9_]*",
                 "CREATE TABLE " + qi(PREFIX + table), sql.strip(), flags=re.I)
    out = re.sub(r"\bINTEGER\s+PRIMARY\s+KEY\s+AUTOINCREMENT\b",
                 "BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY", out, flags=re.I)
    out = re.sub(r"\bINTEGER\s+PRIMARY\s+KEY\b",
                 "BIGINT NOT NULL PRIMARY KEY", out, flags=re.I)
    out = re.sub(r"\bINTEGER\b", "BIGINT", out, flags=re.I)
    out = re.sub(r"\bREAL\b", "DOUBLE", out, flags=re.I)
    out = re.sub(r"\bBLOB\b", "LONGBLOB", out, flags=re.I)
    out = re.sub(r"DEFAULT\s*\(\s*datetime\('now'\)\s*\)",
                 "DEFAULT CURRENT_TIMESTAMP", out, flags=re.I)
    bounded = {
      "id":"VARCHAR(191)", "session_id":"VARCHAR(191)", "key":"VARCHAR(160)", "source_ref":"VARCHAR(512)",
      "kind":"VARCHAR(32)", "status":"VARCHAR(32)", "sender":"VARCHAR(32)",
      "role":"VARCHAR(32)", "level":"VARCHAR(16)", "action":"VARCHAR(64)",
      "event_type":"VARCHAR(100)", "actor":"VARCHAR(100)", "outcome":"VARCHAR(50)",
      "category":"VARCHAR(100)", "memory_type":"VARCHAR(50)", "source":"VARCHAR(100)",
      "grant_source":"VARCHAR(100)", "authentication_state":"VARCHAR(64)",
      "availability_state":"VARCHAR(64)", "name":"VARCHAR(191)",
      "valid_until":"VARCHAR(64)", "research_status":"VARCHAR(32)",
      "source_type":"VARCHAR(32)", "idempotency_key":"VARCHAR(191)"
    }
    for col, typ in bounded.items():
        out = re.sub(r"(?m)(\b" + col + r"\b)\s+TEXT\b", r"\1 " + typ, out, flags=re.I)
    refs = re.findall(r"\bREFERENCES\s+([A-Za-z_][A-Za-z0-9_]*)", out, flags=re.I)
    for ref in refs:
        out = re.sub(r"(\bREFERENCES\s+)" + re.escape(ref) + r"\b",
                     r"\1" + qi(PREFIX + ref), out, flags=re.I)
    out = re.sub(r"\bkey\b", qi("key"), out, flags=re.I)
    out = out.replace("PRIMARY " + qi("key"), "PRIMARY KEY")
    return out

def canon(v):
    if isinstance(v, memoryview): v = v.tobytes()
    if isinstance(v, bytes):
        return {"bytes_sha256": hashlib.sha256(v).hexdigest(), "bytes_len": len(v)}
    return v

def digest(rows):
    h = hashlib.sha256()
    serialized = [json.dumps([canon(v) for v in row], ensure_ascii=False,
                             separators=(",", ":"), default=str) for row in rows]
    for payload in sorted(serialized):
        h.update(payload.encode() + b"\n")
    return h.hexdigest()

def main():
    src_path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "assistant.db"
    src = sqlite3.connect("file:" + str(src_path) + "?mode=ro", uri=True)
    src.execute("PRAGMA foreign_keys=ON")
    names0 = [r[0] for r in src.execute(
      "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    names = [n for n in ORDER if n in names0] + sorted(set(names0) - set(ORDER))
    if not names: raise RuntimeError("No source tables found")
    columns = {n:[r[1] for r in src.execute("PRAGMA table_info(" + qi(n) + ")")] for n in names}

    with mariadb_connection() as dst:
        cur = dst.cursor()
        for n in reversed(names):
            cur.execute("DROP TABLE IF EXISTS " + qi(PREFIX+n))
        dst.commit()
        for n in names:
            sql = src.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (n,)).fetchone()[0]
            cur.execute(ddl_for(sql, n))
        dst.commit()

        for n in names:
            for ix in src.execute("PRAGMA index_list(" + qi(n) + ")").fetchall():
                idx, unique, origin = ix[1], ix[2], ix[3]
                if origin in ("pk", "u"): continue
                ixcols = [r[2] for r in src.execute("PRAGMA index_info(" + qi(idx) + ")")]
                if not ixcols: continue
                uq = "UNIQUE " if unique else ""
                cur.execute("CREATE " + uq + "INDEX " + qi(PREFIX+idx) + " ON " +
                            qi(PREFIX+n) + " (" + ", ".join(qi(c) for c in ixcols) + ")")
        dst.commit()

        report = {}
        for n in names:
            cols = columns[n]
            colsql = ", ".join(qi(c) for c in cols)
            rows = src.execute("SELECT " + colsql + " FROM " + qi(n) + " ORDER BY rowid").fetchall()
            if rows:
                marks = ", ".join(["%s"] * len(cols))
                cur.executemany("INSERT INTO " + qi(PREFIX+n) + " (" + colsql +
                                ") VALUES (" + marks + ")", [tuple(r) for r in rows])
            dst.commit()
            cur.execute("SELECT " + colsql + " FROM " + qi(PREFIX+n) +
                        " ORDER BY " + qi(cols[0]))
            target_rows = [tuple(row[c] for c in cols) for row in cur.fetchall()]
            source_rows = src.execute("SELECT " + colsql + " FROM " + qi(n) + " ORDER BY rowid").fetchall()
            sh, th = digest(source_rows), digest(target_rows)
            report[n] = {"source_rows":len(source_rows), "target_rows":len(target_rows),
                         "source_sha256":sh, "target_sha256":th,
                         "match":len(source_rows)==len(target_rows) and sh==th}

        # Real CRUD probe only in isolated trial table; cleanup before final comparison.
        if "settings" not in columns or not {"key","value"}.issubset(columns["settings"]):
            raise RuntimeError("settings table missing; cannot safely exercise CRUD")
        probe = "__mariadb_migration_probe__"
        cur.execute("INSERT INTO " + qi(PREFIX+"settings") + " ("+qi("key")+","+qi("value")+") VALUES (%s,%s)",
                    (probe, "insert-ok"))
        cur.execute("SELECT "+qi("value")+" FROM "+qi(PREFIX+"settings")+" WHERE "+qi("key")+"=%s", (probe,))
        row = cur.fetchone()
        if not row or row["value"] != "insert-ok": raise RuntimeError("SELECT probe failed")
        cur.execute("UPDATE "+qi(PREFIX+"settings")+" SET "+qi("value")+"=%s WHERE "+qi("key")+"=%s",
                    ("update-ok", probe))
        cur.execute("DELETE FROM "+qi(PREFIX+"settings")+" WHERE "+qi("key")+"=%s", (probe,))
        dst.commit()
        # A dangling child must be rejected: this proves FK enforcement, not just metadata.
        fk_probe = False
        try:
            cur.execute("INSERT INTO "+qi(PREFIX+"assistant_messages")+
                " (conversation_id,sender,content) VALUES (%s,%s,%s)",
                (-987654321, "qwen", "foreign-key-probe"))
            dst.commit()
        except Exception as exc:
            dst.rollback()
            fk_probe = exc.__class__.__name__ == "IntegrityError"
        if not fk_probe:
            raise RuntimeError("MariaDB did not reject an orphan assistant_messages row")

        cur.execute("SELECT COUNT(*) AS n FROM information_schema.KEY_COLUMN_USAGE "
                    "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME LIKE %s AND REFERENCED_TABLE_NAME IS NOT NULL",
                    (PREFIX+"%",))
        fk_count = cur.fetchone()["n"]

    integrity = src.execute("PRAGMA integrity_check").fetchone()[0]
    fk_violations = src.execute("PRAGMA foreign_key_check").fetchall()
    src.close()
    matches = all(x["match"] for x in report.values())
    output = {"source":str(src_path), "target_schema":"deyaa_assistant",
      "trial_table_prefix":PREFIX, "tables":len(names),
      "total_rows":sum(x["source_rows"] for x in report.values()),
      "all_counts_and_hashes_match":matches, "source_integrity_check":integrity,
      "source_fk_violations":len(fk_violations), "target_fk_constraints":fk_count,
      "crud_probe":"INSERT, SELECT, UPDATE, DELETE passed",
      "foreign_key_enforcement":"orphan row rejected", "tables_detail":report}
    out = ROOT / "backups" / "mariadb-trial-report.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(output, ensure_ascii=False, indent=2))
    if not matches or integrity != "ok" or fk_violations:
        raise SystemExit("FAIL: trial validation mismatch")
    print("PASS: all tables, row counts, hashes and CRUD probe verified.")
    print("Report:", out)

if __name__ == "__main__":
    main()
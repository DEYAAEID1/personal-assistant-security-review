#!/usr/bin/env python3
"""Promote the verified migtrial_* snapshot into canonical runtime table names.

Run only while the SQLite assistant service is stopped. Never drops the trial
copy or changes the SQLite source. If promotion fails, newly created canonical
tables are removed and the migtrial_* snapshot remains available.
"""
from __future__ import annotations
import hashlib, json, re, sqlite3, sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from personal_assistant.mariadb import mariadb_connection

PREFIX="migtrial_"
ORDER=["goals","messages","assistant_conversations","bridge_sessions","approval_requests",
 "audit_events","chunks","embeddings","facts","logs","memory","personal_memory",
 "personal_memory_meta","permission_grants","preferences","schema_migrations","settings",
 "tool_registry","assistant_messages","bridge_messages","tasks","personal_memory_audit",
 "training_examples"]

def qi(name):
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*",name): raise ValueError("Unsafe identifier")
    return "`"+name+"`"

def canon(v):
    if isinstance(v,memoryview): v=v.tobytes()
    if isinstance(v,bytes): return {"sha256":hashlib.sha256(v).hexdigest(),"length":len(v)}
    return v

def digest(rows):
    payloads=[json.dumps([canon(v) for v in row],ensure_ascii=False,separators=(",",":"),default=str) for row in rows]
    h=hashlib.sha256()
    for item in sorted(payloads): h.update(item.encode()+b"\n")
    return h.hexdigest()

def main():
    source_path=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/"assistant.db"
    src=sqlite3.connect("file:"+str(source_path)+"?mode=ro",uri=True)
    src.execute("PRAGMA foreign_keys=ON")
    names0=[r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    names=[n for n in ORDER if n in names0]+sorted(set(names0)-set(ORDER))
    cols={n:[r[1] for r in src.execute("PRAGMA table_info("+qi(n)+")")] for n in names}
    created=[]
    with mariadb_connection() as dst:
        cur=dst.cursor()
        existing=set()
        cur.execute("SELECT TABLE_NAME FROM information_schema.tables WHERE table_schema=DATABASE()")
        existing={r["TABLE_NAME"] for r in cur.fetchall()}
        collisions=sorted(set(names)&existing)
        if collisions:
            raise RuntimeError("Refusing to overwrite existing canonical tables: "+", ".join(collisions))
        # Verify the isolated snapshot before promoting it.
        for n in names:
            colsql=", ".join(qi(c) for c in cols[n])
            source_rows=src.execute("SELECT "+colsql+" FROM "+qi(n)).fetchall()
            cur.execute("SELECT "+colsql+" FROM "+qi(PREFIX+n))
            trial_rows=[tuple(r[c] for c in cols[n]) for r in cur.fetchall()]
            if len(source_rows)!=len(trial_rows) or digest(source_rows)!=digest(trial_rows):
                raise RuntimeError("Trial snapshot no longer matches SQLite table "+n)
        try:
            # LIKE preserves types, indexes, uniqueness and check constraints.
            for n in names:
                cur.execute("CREATE TABLE "+qi(n)+" LIKE "+qi(PREFIX+n))
                created.append(n)
            for n in names:
                cur.execute("INSERT INTO "+qi(n)+" SELECT * FROM "+qi(PREFIX+n))
            dst.commit()

            # CREATE TABLE LIKE intentionally omits FKs; restore all declared source FKs.
            fk_count=0
            for child in names:
                fk_rows=src.execute("PRAGMA foreign_key_list("+qi(child)+")").fetchall()
                groups={}
                for fk in fk_rows: groups.setdefault(fk[0],[]).append(fk)
                for fk_id, parts in groups.items():
                    parts.sort(key=lambda x:x[1])
                    parent=parts[0][2]
                    from_cols=", ".join(qi(x[3]) for x in parts)
                    to_cols=", ".join(qi(x[4]) for x in parts)
                    constraint="fk_pa_"+child+"_"+str(fk_id)
                    on_update=parts[0][5]
                    on_delete=parts[0][6]
                    stmt=("ALTER TABLE "+qi(child)+" ADD CONSTRAINT "+qi(constraint)+
                      " FOREIGN KEY ("+from_cols+") REFERENCES "+qi(parent)+" ("+to_cols+")"+
                      " ON UPDATE "+on_update+" ON DELETE "+on_delete)
                    cur.execute(stmt); fk_count+=1
            dst.commit()

            report={}
            for n in names:
                colsql=", ".join(qi(c) for c in cols[n])
                cur.execute("SELECT "+colsql+" FROM "+qi(n))
                target_rows=[tuple(r[c] for c in cols[n]) for r in cur.fetchall()]
                source_rows=src.execute("SELECT "+colsql+" FROM "+qi(n)).fetchall()
                report[n]={"source_rows":len(source_rows),"runtime_rows":len(target_rows),
                           "match":len(source_rows)==len(target_rows) and digest(source_rows)==digest(target_rows)}
            if not all(v["match"] for v in report.values()):
                raise RuntimeError("Canonical runtime table comparison failed")

            cur.execute("INSERT IGNORE INTO "+qi("schema_migrations")+" (version) VALUES (2)")
            dst.commit()

            # Exercise CRUD in canonical runtime tables and verify FK enforcement.
            probe="__runtime_migration_probe__"
            cur.execute("INSERT INTO "+qi("settings")+" ("+qi("key")+","+qi("value")+") VALUES (%s,%s)",(probe,"insert"))
            cur.execute("SELECT "+qi("value")+" FROM "+qi("settings")+" WHERE "+qi("key")+"=%s",(probe,))
            if cur.fetchone()["value"]!="insert": raise RuntimeError("Runtime read-after-write failed")
            cur.execute("UPDATE "+qi("settings")+" SET "+qi("value")+"=%s WHERE "+qi("key")+"=%s",("updated",probe))
            cur.execute("DELETE FROM "+qi("settings")+" WHERE "+qi("key")+"=%s",(probe,))
            dst.commit()
            fk_enforced=False
            try:
                cur.execute("INSERT INTO "+qi("assistant_messages")+" (conversation_id,sender,content) VALUES (%s,%s,%s)",
                            (-987654321,"qwen","fk probe"))
                dst.commit()
            except Exception as exc:
                dst.rollback()
                fk_enforced=exc.__class__.__name__=="IntegrityError"
            if not fk_enforced: raise RuntimeError("Runtime FK enforcement failed")

            result={"status":"promoted","database":"deyaa_assistant","tables":len(names),
              "rows":sum(x["source_rows"] for x in report.values()),"foreign_keys":fk_count,
              "all_tables_match":True,"crud":"INSERT/SELECT/UPDATE/DELETE passed",
              "foreign_key_enforcement":"orphan row rejected","table_comparison":report}
            out=ROOT/"backups"/"mariadb-runtime-promotion-report.json"
            out.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
            print(json.dumps(result,ensure_ascii=False,indent=2))
        except Exception:
            dst.rollback()
            # DDL autocommits; remove only tables created by this invocation.
            for n in reversed(created):
                try: cur.execute("DROP TABLE IF EXISTS "+qi(n))
                except Exception: pass
            dst.commit()
            raise
    src.close()
    print("PASS: canonical MariaDB tables are ready; SQLite source and migtrial snapshot remain intact.")

if __name__=="__main__": main()

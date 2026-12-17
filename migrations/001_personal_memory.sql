-- v1: isolated curated memory; legacy memory/messages tables remain untouched.
CREATE TABLE IF NOT EXISTS personal_memory (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 kind TEXT NOT NULL CHECK(kind IN ('profile','preference','project','episode','skill','environment','tool_note')),
 key TEXT NOT NULL, value_json TEXT NOT NULL,
 source TEXT NOT NULL CHECK(source IN ('user_explicit','user_confirmed','observed','imported')),
 confidence REAL NOT NULL DEFAULT 0.8 CHECK(confidence BETWEEN 0 AND 1),
 sensitivity TEXT NOT NULL DEFAULT 'normal' CHECK(sensitivity IN ('normal','sensitive','secret')),
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL, last_confirmed_at TEXT, valid_until TEXT,
 status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','superseded','archived','disputed')),
 user_confirmed INTEGER NOT NULL DEFAULT 0 CHECK(user_confirmed IN (0,1)),
 source_ref TEXT NOT NULL DEFAULT '', metadata_json TEXT NOT NULL DEFAULT '{}',
 UNIQUE(kind,key,source_ref)
);
CREATE TABLE IF NOT EXISTS personal_memory_audit (
 id INTEGER PRIMARY KEY AUTOINCREMENT, memory_id INTEGER, action TEXT NOT NULL,
 occurred_at TEXT NOT NULL, details_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_personal_memory_lookup ON personal_memory(kind,status,key);
CREATE INDEX IF NOT EXISTS idx_personal_memory_validity ON personal_memory(valid_until,status);

CREATE TABLE IF NOT EXISTS personal_memory_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL);
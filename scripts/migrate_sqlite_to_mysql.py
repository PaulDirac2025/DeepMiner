"""Migrate data from SQLite to MySQL."""
import os
import sqlite3

import pymysql
from pathlib import Path

SQLITE_DB = Path(__file__).parent.parent / "artifacts" / "task1_imported.sqlite"
MYSQL_CONFIG = {
    "host": os.getenv("MYSQL_MIGRATE_HOST", "localhost"),
    "port": int(os.getenv("MYSQL_MIGRATE_PORT", "3306")),
    "user": os.getenv("MYSQL_MIGRATE_USER", "root"),
    "password": os.getenv("MYSQL_MIGRATE_PASSWORD", ""),
    "database": os.getenv("MYSQL_MIGRATE_DB", "financial_report"),
    "charset": "utf8mb4",
}

# SQLite type -> MySQL type mapping
TYPE_MAP = {
    "INTEGER": "INT",
    "REAL": "DOUBLE",
    "TEXT": "TEXT",
    "BLOB": "BLOB",
    "NUMERIC": "DOUBLE",
    "BOOLEAN": "TINYINT(1)",
    "DATETIME": "DATETIME",
    "DATE": "DATE",
    "TIMESTAMP": "TIMESTAMP",
}

def sqlite_type_to_mysql(sqlite_type):
    """Convert SQLite column type to MySQL type."""
    base = sqlite_type.upper().split("(")[0].strip()
    return TYPE_MAP.get(base, "TEXT")

def migrate():
    # Connect to SQLite
    print(f"Connecting to SQLite: {SQLITE_DB}")
    sqlite_conn = sqlite3.connect(str(SQLITE_DB))
    sqlite_conn.row_factory = sqlite3.Row
    sqlite_cur = sqlite_conn.cursor()

    # Get all tables
    sqlite_cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")
    tables = [row[0] for row in sqlite_cur.fetchall()]
    print(f"Found {len(tables)} tables: {tables}")

    # Connect to MySQL
    print(f"Connecting to MySQL: {MYSQL_CONFIG['host']}")
    mysql_conn = pymysql.connect(**MYSQL_CONFIG)
    mysql_cur = mysql_conn.cursor()

    for table in tables:
        print(f"\n--- Processing table: {table} ---")

        # Get SQLite schema
        sqlite_cur.execute(f"PRAGMA table_info('{table}')")
        columns = sqlite_cur.fetchall()
        col_defs = []
        col_names = []
        for col in columns:
            cid, name, dtype, notnull, default, pk = col
            mysql_type = sqlite_type_to_mysql(dtype)
            parts = [f"`{name}` {mysql_type}"]
            if pk:
                parts.append("PRIMARY KEY")
            if notnull and not pk:
                parts.append("NOT NULL")
            col_defs.append(" ".join(parts))
            col_names.append(f"`{name}`")

        # Drop and recreate table in MySQL
        mysql_cur.execute(f"DROP TABLE IF EXISTS `{table}`")
        create_sql = f"CREATE TABLE `{table}` ({', '.join(col_defs)}) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
        mysql_cur.execute(create_sql)
        print(f"  Created table with {len(col_defs)} columns")

        # Get row count
        sqlite_cur.execute(f"SELECT COUNT(*) FROM `{table}`")
        row_count = sqlite_cur.fetchone()[0]
        print(f"  {row_count} rows to migrate")

        # Copy data in batches
        batch_size = 500
        offset = 0
        while offset < row_count:
            sqlite_cur.execute(f"SELECT * FROM `{table}` LIMIT {batch_size} OFFSET {offset}")
            rows = sqlite_cur.fetchall()
            if not rows:
                break

            placeholders = ", ".join(["%s"] * len(col_names))
            insert_sql = f"INSERT INTO `{table}` ({', '.join(col_names)}) VALUES ({placeholders})"

            # Convert rows to tuples, handle None
            data = []
            for row in rows:
                data.append(tuple(None if v is None else v for v in row))

            mysql_cur.executemany(insert_sql, data)
            mysql_conn.commit()
            offset += batch_size
            print(f"  Migrated {min(offset, row_count)}/{row_count} rows")

    # Verify
    print("\n=== Verification ===")
    for table in tables:
        mysql_cur.execute(f"SELECT COUNT(*) FROM `{table}`")
        count = mysql_cur.fetchone()[0]
        print(f"  {table}: {count} rows")

    sqlite_conn.close()
    mysql_conn.close()
    print("\n=== Migration complete! ===")

if __name__ == "__main__":
    migrate()
"""Setup MySQL: reset root password via skip-grant-tables, create database, user, import data."""
import os
import subprocess
import sys
import time
from pathlib import Path

MYSQL_BIN = os.getenv("MYSQL_BIN", r"C:\Program Files\MySQL\MySQL Server 8.0\bin")
MY_INI = os.getenv("MY_INI", r"C:\ProgramData\MySQL\MySQL Server 8.0\my.ini")
SQL_DUMP = Path(__file__).parent.parent / "artifacts" / "task1_imported.sql"
NEW_PWD = "Taidi2026!"
DB_NAME = "financial_report"
READER_USER = "reader"
READER_PWD = "reader123"

def run_admin(args):
    """Run command as admin via Start-Process."""
    cmd = ["Start-Process", "-FilePath", args[0], "-ArgumentList",
           ",".join(f'"{a}"' for a in args[1:]), "-Verb", "RunAs", "-Wait"]
    subprocess.run(["powershell", "-Command"] + cmd, capture_output=True)

def run_cmd(args):
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")

def main():
    mysql_exe = f"{MYSQL_BIN}\\mysql.exe"
    mysqld_exe = f"{MYSQL_BIN}\\mysqld.exe"

    # Step 1: Stop MySQL
    print("=== Step 1: Stop MySQL80 ===")
    run_admin(["net", "stop", "MySQL80"])
    time.sleep(3)

    # Step 2: Start mysqld with --skip-grant-tables
    print("=== Step 2: Start mysqld --skip-grant-tables ===")
    proc = subprocess.Popen(
        [mysqld_exe, f"--defaults-file={MY_INI}", "--skip-grant-tables"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    print("Waiting 8s for mysqld to start...")
    time.sleep(8)

    # Step 3: Reset password
    print("=== Step 3: Reset root password ===")
    reset_sql = f"ALTER USER 'root'@'localhost' IDENTIFIED BY '{NEW_PWD}'; FLUSH PRIVILEGES;"
    r = run_cmd([mysql_exe, "-u", "root", "-e", reset_sql])
    if r.returncode != 0:
        # Try without FLUSH PRIVILEGES first for MySQL 8
        reset_sql2 = f"FLUSH PRIVILEGES; ALTER USER 'root'@'localhost' IDENTIFIED BY '{NEW_PWD}';"
        r = run_cmd([mysql_exe, "-u", "root", "-e", reset_sql2])
    if r.returncode != 0:
        print(f"Password reset FAILED: {r.stderr}")
        print("Trying mysql_native_password approach...")
        reset_sql3 = f"FLUSH PRIVILEGES; ALTER USER 'root'@'localhost' IDENTIFIED WITH mysql_native_password BY '{NEW_PWD}';"
        r = run_cmd([mysql_exe, "-u", "root", "-e", reset_sql3])
    if r.returncode != 0:
        print(f"ALL password reset attempts FAILED: {r.stderr}")
        proc.terminate()
        proc.wait(timeout=10)
        run_admin(["net", "start", "MySQL80"])
        sys.exit(1)
    print("Password reset OK")

    # Step 4: Stop mysqld
    print("=== Step 4: Stop mysqld ===")
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
    time.sleep(3)

    # Step 5: Start MySQL service
    print("=== Step 5: Start MySQL80 service ===")
    run_admin(["net", "start", "MySQL80"])
    time.sleep(5)

    # Step 6: Test connection
    print("=== Step 6: Test root connection ===")
    r = run_cmd([mysql_exe, "-u", "root", f"-p{NEW_PWD}", "-e", "SELECT 'SUCCESS' AS status"])
    if r.returncode != 0:
        print(f"FAILED: {r.stderr}")
        sys.exit(1)
    print(f"Root connection OK: {r.stdout.strip()}")

    # Step 7: Create database and user
    print("=== Step 7: Create database and reader user ===")
    sqls = [
        f"CREATE DATABASE IF NOT EXISTS `{DB_NAME}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;",
        f"DROP USER IF EXISTS '{READER_USER}'@'localhost';",
        f"CREATE USER '{READER_USER}'@'localhost' IDENTIFIED BY '{READER_PWD}';",
        f"GRANT SELECT ON `{DB_NAME}`.* TO '{READER_USER}'@'localhost';",
        f"FLUSH PRIVILEGES;",
    ]
    for sql in sqls:
        r = run_cmd([mysql_exe, "-u", "root", f"-p{NEW_PWD}", "-e", sql])
        if r.returncode != 0:
            print(f"SQL failed: {sql}\n{r.stderr}")
        else:
            print(f"  OK: {sql[:60]}...")

    # Step 8: Import data
    print("=== Step 8: Import SQL dump ===")
    if not SQL_DUMP.exists():
        print(f"SQL dump not found: {SQL_DUMP}")
        sys.exit(1)
    with open(SQL_DUMP, "rb") as f:
        r = subprocess.run(
            [mysql_exe, "-u", "root", f"-p{NEW_PWD}",
             "--default-character-set=utf8mb4", "-D", DB_NAME],
            stdin=f,
            capture_output=True, text=True, encoding="utf-8", errors="replace"
        )
    if r.returncode != 0:
        print(f"Import FAILED: {r.stderr}")
        sys.exit(1)
    print(f"Import OK from {SQL_DUMP}")

    # Step 9: Verify
    print("=== Step 9: Verify data ===")
    r = run_cmd([mysql_exe, "-u", "root", f"-p{NEW_PWD}", "-D", DB_NAME,
                 "-e", "SELECT table_name, table_rows FROM information_schema.tables WHERE table_schema='financial_report'"])
    print(r.stdout)

    # Test reader
    print("=== Step 10: Test reader account ===")
    r = run_cmd([mysql_exe, "-u", READER_USER, f"-p{READER_PWD}", "-D", DB_NAME,
                 "-e", "SELECT COUNT(*) AS total FROM income_sheet"])
    if r.returncode != 0:
        print(f"Reader test FAILED: {r.stderr}")
    else:
        print(f"Reader OK: {r.stdout.strip()}")

    print("\n=== ALL DONE ===")
    print(f"Root: root / {NEW_PWD}")
    print(f"Reader: {READER_USER} / {READER_PWD}")
    print(f"Database: {DB_NAME}")

if __name__ == "__main__":
    main()
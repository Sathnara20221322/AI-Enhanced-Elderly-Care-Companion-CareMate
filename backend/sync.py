# sync.py

import os
import sqlite3
import pandas as pd

DATA_DIR     = os.path.join(os.path.dirname(__file__), 'data')
DB_PATH      = os.path.join(DATA_DIR, 'caremate.db')
HEALTH_CSV   = os.path.join(DATA_DIR, 'health_monitoring.csv')
SAFETY_CSV   = os.path.join(DATA_DIR, 'safety_monitoring.csv')
REMINDER_CSV = os.path.join(DATA_DIR, 'daily_reminder.csv')

HEALTH_COLS = [
    'Device-ID/User-ID',
    'Timestamp',
    'Heart Rate',
    'Heart Rate Below/Above Threshold (Yes/No)',
    'Blood Pressure',
    'Blood Pressure Below/Above Threshold (Yes/No)',
    'Glucose Levels',
    'Glucose Levels Below/Above Threshold (Yes/No)',
    'Oxygen Saturation (SpO\u2082%)',
    'SpO\u2082 Below Threshold (Yes/No)',
    'Alert Triggered (Yes/No)',
    'Caregiver Notified (Yes/No)',
]

SAFETY_COLS = [
    'Device-ID/User-ID',
    'Timestamp',
    'Movement Activity',
    'Fall Detected (Yes/No)',
    'Impact Force Level',
    'Post-Fall Inactivity Duration (Seconds)',
    'Location',
    'Alert Triggered (Yes/No)',
    'Caregiver Notified (Yes/No)',
]

REMINDER_COLS = [
    'Device-ID/User-ID',
    'Timestamp',
    'Reminder Type',
    'Scheduled Time',
    'Reminder Sent (Yes/No)',
    'Acknowledged (Yes/No)',
    'Frequency',
    'Last_Alerted_Date',
    'Last_Acknowledged_Date',
]

TABLE_MAP = {
    'health_monitoring' : (HEALTH_CSV,   HEALTH_COLS),
    'safety_monitoring' : (SAFETY_CSV,   SAFETY_COLS),
    'daily_reminder'    : (REMINDER_CSV, REMINDER_COLS),
}


# Internal helpers

def _get_conn():
    os.makedirs(DATA_DIR, exist_ok=True)
    return sqlite3.connect(DB_PATH)

def _ensure_tables(conn):
    """Create tables with TEXT columns if they don't exist yet."""
    cur = conn.cursor()
    for table, (_, cols) in TABLE_MAP.items():
        col_defs = ', '.join(f'"{c}" TEXT' for c in cols)
        cur.execute(f'CREATE TABLE IF NOT EXISTS "{table}" ({col_defs})')
    conn.commit()

def _db_has_data(conn):
    """Return True if at least one table has rows (i.e. a real backup exists)."""
    cur = conn.cursor()
    for table in TABLE_MAP:
        try:
            cur.execute(f'SELECT COUNT(*) FROM "{table}"')
            if cur.fetchone()[0] > 0:
                return True
        except sqlite3.OperationalError:
            pass
    return False

def _csvs_exist():
    """Return True if ALL three CSV files are present on disk."""
    return all(os.path.exists(p) for p, _ in TABLE_MAP.values())


# STARTUP

def restore_csvs_from_db():
    """
    Called at server startup BEFORE anything reads the CSV files.

    Logic:
      • CSVs already exist  → nothing to do (first run, or crash recovery)
      • CSVs missing + DB has data → write CSVs from DB (normal startup)
      • CSVs missing + DB empty/missing → fatal: print clear error message
    """
    if _csvs_exist():
        print('[sync] CSV files found — no restore needed.')
        return

    print('[sync] CSV files not found — checking database...')

    if not os.path.exists(DB_PATH):
        print('[sync] ✗ No database found and no CSV files present.')
        print('[sync]   Place the original CSV files in the data/ folder and restart.')
        return

    conn = _get_conn()
    _ensure_tables(conn)

    if not _db_has_data(conn):
        conn.close()
        print('[sync] ✗ Database exists but is empty — no data to restore.')
        print('[sync]   Place the original CSV files in the data/ folder and restart.')
        return

    print('[sync] Restoring CSV files from database…')
    for table, (csv_path, cols) in TABLE_MAP.items():
        try:
            df = pd.read_sql(f'SELECT * FROM "{table}"', conn, dtype=str).fillna('')
            for col in cols:
                if col not in df.columns:
                    df[col] = ''
            present = [c for c in cols if c in df.columns]
            df[present].to_csv(csv_path, index=False)
            print(f'[sync]   ✓ {os.path.basename(csv_path)}  ({len(df):,} rows)')
        except Exception as e:
            print(f'[sync]   ✗ {table}: {e}')

    conn.close()
    print('[sync] Restore complete.\n')

# SHUTDOWN

def backup_csvs_to_db():
    """
    Called when the server is stopping.
    Reads all 3 CSVs → overwrites SQLite tables → deletes the CSV files.

    Safe: if a CSV doesn't exist it is skipped silently.
    Safe: if any table fails, CSV files are kept as fallback.
    """
    # Check there's anything to back up
    any_csv = any(os.path.exists(p) for p, _ in TABLE_MAP.values())
    if not any_csv:
        print('[sync] No CSV files to back up — skipping.')
        return

    print('[sync] Backing up CSV files to database…')
    conn    = _get_conn()
    _ensure_tables(conn)
    cur     = conn.cursor()
    all_ok  = True

    for table, (csv_path, cols) in TABLE_MAP.items():
        if not os.path.exists(csv_path):
            print(f'[sync]   – {os.path.basename(csv_path)} missing, skipped.')
            continue
        try:
            df = pd.read_csv(csv_path, dtype=str).fillna('')
            for col in cols:
                if col not in df.columns:
                    df[col] = ''
            cur.execute(f'DELETE FROM "{table}"')
            df[cols].to_sql(table, conn, if_exists='append', index=False)
            conn.commit()
            print(f'[sync]   ✓ {os.path.basename(csv_path)}  ({len(df):,} rows → DB)')
        except Exception as e:
            print(f'[sync]   ✗ {table}: {e}')
            all_ok = False

    conn.close()

    if all_ok:
        for _, (csv_path, _) in TABLE_MAP.items():
            if os.path.exists(csv_path):
                os.remove(csv_path)
                print(f'[sync]   🗑  Deleted {os.path.basename(csv_path)}')
        print('[sync] Backup complete. CSVs deleted.\n')
    else:
        print('[sync] ⚠ Errors during backup — CSV files kept as safety fallback.\n')

# CLI  —  python sync.py backup | restore | status

if __name__ == '__main__':
    import sys
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'status'

    if cmd == 'backup':
        backup_csvs_to_db()

    elif cmd == 'restore':
        for _, (csv_path, _) in TABLE_MAP.items():
            if os.path.exists(csv_path):
                os.remove(csv_path)
        restore_csvs_from_db()

    elif cmd == 'status':
        print('=== CareMate Sync Status ===')
        print(f'DB path  : {DB_PATH}')
        print(f'DB exists: {os.path.exists(DB_PATH)}')
        for table, (csv_path, _) in TABLE_MAP.items():
            exists = os.path.exists(csv_path)
            rows   = ''
            if exists:
                try:
                    rows = f'  ({len(pd.read_csv(csv_path)):,} rows)'
                except Exception:
                    rows = '  (unreadable)'
            print(f'  {os.path.basename(csv_path):35s} {"✓ exists" if exists else "✗ missing"}{rows}')
        if os.path.exists(DB_PATH):
            conn = _get_conn()
            _ensure_tables(conn)
            cur = conn.cursor()
            print('\nDB tables:')
            for table in TABLE_MAP:
                try:
                    cur.execute(f'SELECT COUNT(*) FROM "{table}"')
                    print(f'  {table:30s} {cur.fetchone()[0]:,} rows')
                except Exception:
                    print(f'  {table:30s} (table missing)')
            conn.close()
    else:
        print('Usage: python sync.py backup | restore | status')
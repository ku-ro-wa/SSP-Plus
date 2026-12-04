import os
import sqlite3


def _column_exists(cursor, table, column):
    """Whether `column` is present on `table`, via PRAGMA table_info (SQLite
    has no ADD COLUMN IF NOT EXISTS, so callers use this to stay idempotent)."""
    cursor.execute(f"PRAGMA table_info({table})")
    return any(row[1] == column for row in cursor.fetchall())


def _add_column_if_missing(cursor, table, column, column_def):
    """Idempotently add `column` to an already-existing `table`. Safe to call
    against a table created fresh this run (no-op, since CREATE TABLE never
    defines this column itself) or one that predates the column (adds it
    without touching existing rows)."""
    if not _column_exists(cursor, table, column):
        cursor.execute(f"ALTER TABLE {table} ADD COLUMN {column} {column_def}")


def ensure_admin_actions_table(conn):
    """Create the operator-change audit table (issue #134) if it's missing. Run
    by init_db() and by the dashboard's open_db(), which can meet a DB the
    kiosk app hasn't restarted onto this version yet."""
    conn.execute('''
    CREATE TABLE IF NOT EXISTS admin_actions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        timestamp DATETIME NOT NULL,
        actor TEXT NOT NULL,
        location TEXT NOT NULL,
        source_ip TEXT,
        action TEXT NOT NULL,
        old_value TEXT,
        new_value TEXT
    )
    ''')
    conn.commit()


def ensure_payment_recovery_tables(conn):
    """Power-loss recovery (ADR 0011, issue #156). Idempotent; run by init_db()
    and by the dashboard's open_db().

    pending_payments is the journal of payments in progress: one row per payment
    from its first coin (or its commit, for one paid by Voucher alone) until its
    outcome is recorded. A row found at startup belongs to a run that never
    finished it. interrupted_payments is what recovery made of such a row: what
    the customer is owed, until an operator settles it."""
    conn.execute('''
    CREATE TABLE IF NOT EXISTS pending_payments (
        journal_id TEXT PRIMARY KEY,
        payment_ref TEXT,
        cash_received TEXT NOT NULL,
        coins_1_out INTEGER NOT NULL DEFAULT 0,
        coins_5_out INTEGER NOT NULL DEFAULT 0,
        total_cost REAL NOT NULL,
        source TEXT,
        summary TEXT,
        started_at DATETIME NOT NULL,
        updated_at DATETIME NOT NULL
    )
    ''')
    conn.execute('''
    CREATE TABLE IF NOT EXISTS interrupted_payments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        payment_ref TEXT UNIQUE NOT NULL,
        interrupted_at DATETIME NOT NULL,
        recovered_at DATETIME NOT NULL,
        stage TEXT NOT NULL,
        cash_received REAL NOT NULL,
        voucher_applied REAL NOT NULL,
        change_dispensed REAL NOT NULL,
        amount_owed INTEGER NOT NULL,
        status TEXT NOT NULL DEFAULT 'owed',
        settled_at DATETIME,
        settled_how TEXT,
        settled_by TEXT,
        alerted_at DATETIME
    )
    ''')
    # Pages printed before a cut (issue #182): the job's sheets in the order they
    # come out, the printer's own page count when it started, and the sheets
    # seen printed so far (managers/print_progress.py).
    cursor = conn.cursor()
    cursor.row_factory = None  # DatabaseManager's connection returns dicts; the PRAGMA check indexes
    for table in ('pending_payments', 'interrupted_payments'):
        _add_column_if_missing(cursor, table, 'print_plan', 'TEXT')
        _add_column_if_missing(cursor, table, 'printer_count_start', 'INTEGER')
        _add_column_if_missing(cursor, table, 'sheets_seen', 'INTEGER')
    # What the amount owed is based on: 'printer' (its page count), 'progress'
    # (the sheets seen while printing, or the files marked printed), or NULL
    # (whole files, as before). count_pending: the printer hasn't been asked yet.
    _add_column_if_missing(cursor, 'interrupted_payments', 'sheets_printed', 'INTEGER')
    _add_column_if_missing(cursor, 'interrupted_payments', 'sheets_from', 'TEXT')
    _add_column_if_missing(cursor, 'interrupted_payments', 'count_pending', 'INTEGER NOT NULL DEFAULT 0')
    conn.commit()


# Settings key marking that users.role holds the current role names. Its
# absence means the rows (if any) still use the original names.
DASHBOARD_ROLES_VERSION_KEY = 'dashboard_roles_version'


def migrate_dashboard_roles(conn):
    """One-time rename of Admin Dashboard roles: `dev` -> `admin` (full
    read/write) and `admin` -> `operator` (read-only). Both are remapped in
    one statement so an old read-only `admin` never briefly holds the new,
    privileged meaning. Guarded by a settings marker because this runs on
    every init_db() and every dashboard/CLI DB open — rerunning it would
    demote every new `admin` to `operator`. A DB without the tables yet has
    nothing to migrate; the next init_db() creates them and sets the marker."""
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT 1 FROM settings WHERE key = ?", (DASHBOARD_ROLES_VERSION_KEY,))
        if cursor.fetchone():
            return
        cursor.execute(
            "UPDATE users SET role = CASE role WHEN 'admin' THEN 'operator' WHEN 'dev' THEN 'admin' ELSE role END"
        )
        cursor.execute(
            "INSERT INTO settings (key, value) VALUES (?, '2')", (DASHBOARD_ROLES_VERSION_KEY,)
        )
        conn.commit()
    except sqlite3.OperationalError:
        return


def migrate_transaction_files(conn):
    """Multi-file transactions (#119): the transaction_files table and
    transactions.file_count. Idempotent; called by init_db() and by the Admin
    Dashboard's open_db(), which can run before the kiosk restarts on new code.
    Rows from before this change keep file_count 1 and get no file rows. A DB
    without a transactions table yet has nothing to migrate."""
    cursor = conn.cursor()
    cursor.row_factory = None  # DatabaseManager's connection returns dicts; the PRAGMA check indexes
    try:
        cursor.execute("PRAGMA table_info(transactions)")
        if not cursor.fetchall():
            return
        _add_column_if_missing(cursor, 'transactions', 'file_count', 'INTEGER NOT NULL DEFAULT 1')
        # A `cancelled` print's revenue: the price of the sheets that came out (ADR 0013).
        # NULL for every other status, whose revenue follows from the status.
        _add_column_if_missing(cursor, 'transactions', 'revenue', 'REAL')
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS transaction_files (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            payment_ref TEXT NOT NULL,
            position INTEGER NOT NULL,
            file_name TEXT NOT NULL,
            pages INTEGER NOT NULL,
            copies INTEGER NOT NULL,
            color_mode TEXT NOT NULL,
            cost REAL NOT NULL,
            status TEXT NOT NULL,
            UNIQUE (payment_ref, position)
        )
        ''')
        conn.commit()
    except sqlite3.OperationalError:
        return


def default_db_path():
    """The kiosk's database file, next to this module (whatever the CWD)."""
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ssp_database.db')


def init_db(db_path=None):
    """Initialize the database and create tables if they don't exist"""
    if db_path is None:
        db_path = default_db_path()
        os.makedirs(os.path.dirname(db_path), exist_ok=True)

    print(f"Database path: {db_path}")

    # Connect to database (creates it if it doesn't exist)
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    print("Creating database tables...")

    # Create Transactions table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS transactions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        timestamp DATETIME NOT NULL,
        file_name TEXT NOT NULL,
        pages INTEGER NOT NULL,
        copies INTEGER NOT NULL,
        color_mode TEXT NOT NULL,
        total_cost REAL NOT NULL,
        amount_paid REAL NOT NULL,
        change_given REAL NOT NULL,
        status TEXT NOT NULL,
        error_message TEXT
    )
    ''')
    print("OK - Created transactions table")

    # Source column (which intake path a transaction came through — see
    # CONTEXT.md's Source term: usb/wifi/email/scanner). Added via migration
    # rather than the CREATE TABLE above so the same idempotent path handles
    # both a brand-new table and a pre-existing one that predates this column.
    _add_column_if_missing(cursor, 'transactions', 'source', 'TEXT')
    print("OK - Ensured transactions.source column")

    # Create CashInventory table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS cash_inventory (
        denomination REAL PRIMARY KEY,
        count INTEGER NOT NULL,
        type TEXT NOT NULL,
        last_updated DATETIME NOT NULL
    )
    ''')
    print("OK - Created cash_inventory table")

    # Cash collections (issue #110): what the operator counted and took out,
    # recorded just before every cash_inventory count is zeroed. Additive only.
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS cash_collections (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        collected_at DATETIME NOT NULL,
        total REAL NOT NULL,
        note TEXT
    )
    ''')
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS cash_collection_items (
        collection_id INTEGER NOT NULL,
        denomination REAL NOT NULL,
        type TEXT NOT NULL,
        count INTEGER NOT NULL
    )
    ''')
    print("OK - Created cash_collections tables")

    # Create ErrorLog table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS error_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        timestamp DATETIME NOT NULL,
        error_type TEXT NOT NULL,
        error_message TEXT NOT NULL,
        screen_name TEXT NOT NULL,
        resolved BOOLEAN DEFAULT FALSE
    )
    ''')
    print("OK - Created error_log table")

    # Create PrinterStatus table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS printer_status (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        timestamp DATETIME NOT NULL,
        paper_count INTEGER NOT NULL,
        ink_level INTEGER,
        status TEXT NOT NULL
    )
    ''')
    print("OK - Created printer_status table")

    # Create CMYK Ink Levels table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS cmyk_ink_levels (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        timestamp DATETIME NOT NULL,
        cyan_level REAL NOT NULL,
        magenta_level REAL NOT NULL,
        yellow_level REAL NOT NULL,
        black_level REAL NOT NULL,
        last_updated DATETIME NOT NULL
    )
    ''')
    print("OK - Created cmyk_ink_levels table")

    # Create Settings table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    )
    ''')
    print("OK - Created settings table")

    # Create Sessions table (OTP + QR sessions for Wi-Fi/email intake — see managers/session_manager.py)
    # `files` is a JSON-encoded list of {"path": ..., "original_filename": ...}
    # objects (one session can carry several uploaded files) rather than a
    # child table — session file counts are small and nothing needs to query
    # individual files across sessions.
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id TEXT UNIQUE NOT NULL,
        otp_hash TEXT NOT NULL,
        source TEXT NOT NULL,
        files TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending',
        failed_attempts INTEGER NOT NULL DEFAULT 0,
        created_at DATETIME NOT NULL,
        expires_at DATETIME NOT NULL,
        metadata TEXT
    )
    ''')
    print("OK - Created sessions table")

    # Vouchers (see CONTEXT.md "Vouchers", docs/adr/0003). Values are whole pesos.
    # No status column: active = remaining_value > 0 AND expires_at > now.
    # payment_ref ties a voucher / its applications to the transactions row
    # logged later (transactions.payment_ref), since the transaction id doesn't
    # exist yet when the voucher is issued or applied.
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS vouchers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        voucher_id TEXT UNIQUE NOT NULL,
        code_hash TEXT NOT NULL,
        initial_value INTEGER NOT NULL,
        remaining_value INTEGER NOT NULL,
        created_at DATETIME NOT NULL,
        expires_at DATETIME NOT NULL,
        payment_ref TEXT
    )
    ''')
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS voucher_applications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        voucher_id TEXT NOT NULL,
        amount INTEGER NOT NULL,
        payment_ref TEXT,
        applied_at DATETIME NOT NULL
    )
    ''')
    print("OK - Created voucher tables")

    # Accounting: cash / change / voucher credit as distinct amounts (ADR 0003).
    # amount_paid stays "cash received"; change_given stays "change owed".
    _add_column_if_missing(cursor, 'transactions', 'change_dispensed', 'REAL')
    _add_column_if_missing(cursor, 'transactions', 'voucher_issued', 'REAL NOT NULL DEFAULT 0')
    _add_column_if_missing(cursor, 'transactions', 'voucher_applied', 'REAL NOT NULL DEFAULT 0')
    _add_column_if_missing(cursor, 'transactions', 'payment_ref', 'TEXT')
    # One transactions row per payment: settlement and the print outcome find it by payment_ref.
    try:
        cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_transactions_payment_ref "
                       "ON transactions(payment_ref) WHERE payment_ref IS NOT NULL")
    except sqlite3.Error as e:
        print(f"WARNING: could not create unique payment_ref index: {e}")

    # Create Email Intake Log table (for tracking email intake processing outcomes)
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS email_intake_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uidvalidity INTEGER NOT NULL,   -- from IMAP; UIDs are only unique per UIDVALIDITY epoch
    uid INTEGER NOT NULL,           -- IMAP UID, not sequence number
    message_id TEXT,                -- Message-ID header, belt-and-suspenders vs UID resets
    outcome TEXT NOT NULL,          -- 'accepted' | 'rejected_subject' | 'rejected_attachment' | 'error'
    session_id TEXT,                -- FK-ish to sessions.session_id, NULL if rejected
    processed_at DATETIME NOT NULL,
    UNIQUE(uidvalidity, uid)
    )
    ''')
    print("OK - Created email_intake_log table")

    # Create Users table (Admin Dashboard accounts — see CONTEXT.md's
    # "Dashboard role" term and docs/adr/0002-admin-dashboard-auth-and-
    # remote-access-architecture.md. Unrelated to the touchscreen ADMIN_PIN.
    # `role` is free-form text rather than a CHECK/enum constraint so more
    # roles can be added later without a migration that touches existing
    # rows. `failed_attempts`/`locked_until` are provisioned now (unused
    # until lockout logic lands) for the same reason — no later migration
    # needed to add them.
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL,
        created_at DATETIME NOT NULL,
        failed_attempts INTEGER NOT NULL DEFAULT 0,
        locked_until DATETIME
    )
    ''')
    print("OK - Created users table")

    # Create Dashboard Login Log table (issue #14's login audit log — every
    # login attempt against the Admin Dashboard, successful or not).
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS dashboard_login_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        timestamp DATETIME NOT NULL,
        username TEXT NOT NULL,
        success BOOLEAN NOT NULL,
        source_ip TEXT
    )
    ''')
    print("OK - Created dashboard_login_log table")

    # Initialize default settings if they don't exist
    cursor.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('paper_count', '100')")
    print("OK - Initialized paper_count setting")
    # Voucher defaults (ADR 0003); INSERT OR IGNORE keeps an operator's own values.
    cursor.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('voucher_expiry_days', '30')")
    cursor.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('low_change_warning_threshold', '20')")
    print("OK - Initialized voucher settings")

    # Initialize default CMYK ink levels if none exist
    cursor.execute("SELECT COUNT(*) FROM cmyk_ink_levels")
    cmyk_count = cursor.fetchone()[0]
    if cmyk_count == 0:
        from datetime import datetime
        cursor.execute("""
            INSERT INTO cmyk_ink_levels (cyan_level, magenta_level, yellow_level, black_level, timestamp, last_updated)
            VALUES (100.0, 100.0, 100.0, 100.0, ?, ?)
        """, (datetime.now(), datetime.now()))
        print("OK - Initialized default CMYK ink levels (100%)")
    else:
        print("OK - CMYK ink levels already exist")

    conn.commit()
    migrate_dashboard_roles(conn)
    ensure_admin_actions_table(conn)
    migrate_transaction_files(conn)
    ensure_payment_recovery_tables(conn)
    conn.close()
    print("OK - Database initialization complete")

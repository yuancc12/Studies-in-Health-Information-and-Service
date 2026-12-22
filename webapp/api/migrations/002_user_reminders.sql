-- ╔══════════════════════════════════════════════════════════════════╗
-- ║  HealthAgent · Migration 002 — UserReminder (self-reminders)      ║
-- ║  Target: SQL Server 2019+ (ODBC Driver 17/18)                     ║
-- ║  Idempotent: safe to re-run                                       ║
-- ╚══════════════════════════════════════════════════════════════════╝
--
-- Conventions match migration 001:
--   * dbo. schema prefix
--   * OBJECT_ID(N'dbo.X', N'U') existence checks
--   * N'' string literals, NVARCHAR columns
--   * DATETIME2 timestamps with SYSDATETIME() defaults
--
-- Purpose: single-user self-reminders (e.g. "提醒我 14:15 看醫生").
-- Distinct from dbo.Reminder, which is patient-scoped and lives in
-- browser-agent-test/schema.sql. All UserReminder rows push to
-- LINE_DEFAULT_USER_ID at fire time.

USE HealthAgent;
GO

-- ──────────────────────────────────────────────────────────────────
-- 1. UserReminder — one-shot self-reminders pushed via LINE
-- ──────────────────────────────────────────────────────────────────
IF OBJECT_ID(N'dbo.UserReminder', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.UserReminder (
        reminder_id   INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
        title         NVARCHAR(200)     NOT NULL,
        body          NVARCHAR(MAX)     NULL,
        scheduled_at  DATETIME2         NOT NULL,                    -- when to fire
        fired_at      DATETIME2         NULL,                        -- NULL = pending
        active        BIT               NOT NULL
            CONSTRAINT DF_UserReminder_Active DEFAULT 1,
        created_at    DATETIME2         NOT NULL
            CONSTRAINT DF_UserReminder_CreatedAt DEFAULT SYSDATETIME()
    );
END
GO

-- ──────────────────────────────────────────────────────────────────
-- 2. Filtered index — the hot query the scheduler runs every 30s:
--      "give me every active, unfired reminder whose time has come"
-- ──────────────────────────────────────────────────────────────────
IF NOT EXISTS (
    SELECT 1
      FROM sys.indexes
     WHERE name = N'IX_UserReminder_Due'
       AND object_id = OBJECT_ID(N'dbo.UserReminder')
)
BEGIN
    CREATE INDEX IX_UserReminder_Due
        ON dbo.UserReminder(scheduled_at)
        WHERE active = 1 AND fired_at IS NULL;
END
GO

-- ──────────────────────────────────────────────────────────────────
-- 完成確認
-- ──────────────────────────────────────────────────────────────────
PRINT N'━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━';
PRINT N'Migration 002_user_reminders applied';
PRINT N'━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━';
GO

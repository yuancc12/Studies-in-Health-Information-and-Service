-- ╔══════════════════════════════════════════════════════════════════╗
-- ║  HealthAgent · Migration 001 — Users & RBAC                       ║
-- ║  Target: SQL Server 2019+ (ODBC Driver 17/18)                     ║
-- ║  Idempotent: safe to re-run                                       ║
-- ╚══════════════════════════════════════════════════════════════════╝
--
-- Conventions match browser-agent-test/schema.sql:
--   * dbo. schema prefix
--   * OBJECT_ID(N'dbo.X', N'U') existence checks
--   * N'' string literals, NVARCHAR columns
--   * DATETIME2 timestamps with SYSDATETIME() defaults
--   * FK naming: FK_<Child>_<ParentDescriptor>
--   * Index naming: IX_<Table>_<Cols>

USE HealthAgent;
GO

-- ──────────────────────────────────────────────────────────────────
-- 1. Users — staff / admin accounts for the web UI
-- ──────────────────────────────────────────────────────────────────
IF OBJECT_ID(N'dbo.Users', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.Users (
        user_id         INT IDENTITY(1,1)  NOT NULL PRIMARY KEY,
        username        NVARCHAR(50)       NOT NULL UNIQUE,
        password_hash   NVARCHAR(200)      NOT NULL,                 -- bcrypt (passlib)
        display_name    NVARCHAR(100)      NULL,
        role            NVARCHAR(20)       NOT NULL
            DEFAULT N'staff',
        is_active       BIT                NOT NULL DEFAULT 1,
        created_at      DATETIME2          NOT NULL DEFAULT SYSDATETIME(),
        last_login_at   DATETIME2          NULL,

        CONSTRAINT CK_Users_Role
            CHECK (role IN (N'super_admin', N'admin', N'staff'))
    );

    CREATE INDEX IX_Users_Username ON dbo.Users(username);
END
GO

-- ──────────────────────────────────────────────────────────────────
-- 2. Patient.assigned_user_id — staff only see patients assigned to them
-- ──────────────────────────────────────────────────────────────────
IF NOT EXISTS (
    SELECT 1
      FROM sys.columns
     WHERE object_id = OBJECT_ID(N'dbo.Patient')
       AND name      = N'assigned_user_id'
)
BEGIN
    ALTER TABLE dbo.Patient ADD assigned_user_id INT NULL;
END
GO

-- FK added in its own batch so the column is guaranteed visible.
IF NOT EXISTS (
    SELECT 1
      FROM sys.foreign_keys
     WHERE name = N'FK_Patient_AssignedUser'
       AND parent_object_id = OBJECT_ID(N'dbo.Patient')
)
BEGIN
    ALTER TABLE dbo.Patient
        ADD CONSTRAINT FK_Patient_AssignedUser
            FOREIGN KEY (assigned_user_id) REFERENCES dbo.Users(user_id);
END
GO

-- Filtered index for the hot query: "list patients assigned to user X".
-- SQL Server has no CREATE INDEX IF NOT EXISTS, so we gate on sys.indexes.
IF NOT EXISTS (
    SELECT 1
      FROM sys.indexes
     WHERE name = N'IX_Patient_AssignedUser'
       AND object_id = OBJECT_ID(N'dbo.Patient')
)
BEGIN
    CREATE INDEX IX_Patient_AssignedUser
        ON dbo.Patient(assigned_user_id)
        WHERE assigned_user_id IS NOT NULL;
END
GO

-- ──────────────────────────────────────────────────────────────────
-- 完成確認
-- ──────────────────────────────────────────────────────────────────
PRINT N'━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━';
PRINT N'Migration 001_users_and_rbac applied';
PRINT N'━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━';
GO

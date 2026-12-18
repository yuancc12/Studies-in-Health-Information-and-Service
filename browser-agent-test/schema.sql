-- ╔══════════════════════════════════════════════════════════════════╗
-- ║  HealthAgent · SQL Server Schema                                  ║
-- ║  Target: SQL Server 2019+ (ODBC Driver 17/18)                     ║
-- ║  Run:    開 SSMS → 新查詢 → 貼上 → F5                              ║
-- ╚══════════════════════════════════════════════════════════════════╝

-- ──────────────────────────────────────────────────────────────────
-- 0. 建 Database（已存在就跳過）
-- ──────────────────────────────────────────────────────────────────
IF NOT EXISTS (SELECT name FROM sys.databases WHERE name = N'HealthAgent')
BEGIN
    CREATE DATABASE HealthAgent
    COLLATE Chinese_Taiwan_Stroke_CI_AS;   -- 繁中排序
END
GO

USE HealthAgent;
GO

-- ──────────────────────────────────────────────────────────────────
-- 1. Patient — 病患主檔
-- ──────────────────────────────────────────────────────────────────
IF OBJECT_ID(N'dbo.Patient', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.Patient (
        patient_id      INT IDENTITY(1,1)  NOT NULL PRIMARY KEY,
        patient_no      NVARCHAR(50)       NOT NULL UNIQUE,     -- 病號
        name            NVARCHAR(50)       NOT NULL,
        dob             DATE               NULL,                -- 生日
        id_last4        NVARCHAR(4)        NULL,                -- 身分證後4碼 (綁定驗證)
        phone           NVARCHAR(20)       NULL,
        is_active       BIT                NOT NULL DEFAULT 1,  -- 軟刪除旗標
        created_at      DATETIME2          NOT NULL DEFAULT SYSDATETIME(),
        updated_at      DATETIME2          NOT NULL DEFAULT SYSDATETIME()
    );

    CREATE INDEX IX_Patient_PatientNo ON dbo.Patient(patient_no);
END
GO

-- ──────────────────────────────────────────────────────────────────
-- 2. LineBinding — LINE userId ↔ Patient 綁定
-- ──────────────────────────────────────────────────────────────────
IF OBJECT_ID(N'dbo.LineBinding', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.LineBinding (
        binding_id      INT IDENTITY(1,1)  NOT NULL PRIMARY KEY,
        patient_id      INT                NOT NULL,
        line_user_id    NVARCHAR(50)       NOT NULL UNIQUE,     -- LINE U...
        display_name    NVARCHAR(100)      NULL,                -- LINE 暱稱快照
        verified        BIT                NOT NULL DEFAULT 0,
        otp_code        NVARCHAR(10)       NULL,                -- 綁定時發的一次性碼
        otp_expires_at  DATETIME2          NULL,
        bound_at        DATETIME2          NULL,
        created_at      DATETIME2          NOT NULL DEFAULT SYSDATETIME(),

        CONSTRAINT FK_LineBinding_Patient
            FOREIGN KEY (patient_id) REFERENCES dbo.Patient(patient_id)
            ON DELETE CASCADE
    );

    CREATE INDEX IX_LineBinding_LineUserId ON dbo.LineBinding(line_user_id);
    CREATE INDEX IX_LineBinding_PatientId  ON dbo.LineBinding(patient_id);
END
GO

-- ──────────────────────────────────────────────────────────────────
-- 3. Reminder — 提醒排程
-- ──────────────────────────────────────────────────────────────────
IF OBJECT_ID(N'dbo.Reminder', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.Reminder (
        reminder_id     INT IDENTITY(1,1)  NOT NULL PRIMARY KEY,
        patient_id      INT                NOT NULL,
        reminder_type   NVARCHAR(20)       NOT NULL,            -- med / appointment / checkup / custom
        title           NVARCHAR(200)      NOT NULL,
        body            NVARCHAR(MAX)      NULL,
        scheduled_at    DATETIME2          NOT NULL,            -- 首次觸發
        repeat_rule     NVARCHAR(50)       NULL,                -- daily / weekly:MON,WED / once / cron:...
        next_fire_at    DATETIME2          NOT NULL,            -- scheduler 下次要查這個
        active          BIT                NOT NULL DEFAULT 1,
        last_sent_at    DATETIME2          NULL,
        created_at      DATETIME2          NOT NULL DEFAULT SYSDATETIME(),

        CONSTRAINT FK_Reminder_Patient
            FOREIGN KEY (patient_id) REFERENCES dbo.Patient(patient_id)
            ON DELETE CASCADE,

        CONSTRAINT CK_Reminder_Type
            CHECK (reminder_type IN (N'med', N'appointment', N'checkup', N'custom'))
    );

    -- 排程器會每分鐘跑 WHERE active=1 AND next_fire_at<=NOW() → 這個 index 是熱路徑
    CREATE INDEX IX_Reminder_NextFire ON dbo.Reminder(active, next_fire_at)
        INCLUDE (patient_id, reminder_type, title);
    CREATE INDEX IX_Reminder_PatientId ON dbo.Reminder(patient_id);
END
GO

-- ──────────────────────────────────────────────────────────────────
-- 4. Conversation — 對話 session
-- ──────────────────────────────────────────────────────────────────
IF OBJECT_ID(N'dbo.Conversation', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.Conversation (
        conversation_id INT IDENTITY(1,1)  NOT NULL PRIMARY KEY,
        patient_id      INT                NOT NULL,
        title           NVARCHAR(200)      NULL,                -- AI 自動摘要
        started_at      DATETIME2          NOT NULL DEFAULT SYSDATETIME(),
        last_active_at  DATETIME2          NOT NULL DEFAULT SYSDATETIME(),

        CONSTRAINT FK_Conversation_Patient
            FOREIGN KEY (patient_id) REFERENCES dbo.Patient(patient_id)
            ON DELETE CASCADE
    );

    -- 找「這個患者最近的對話」熱查詢
    CREATE INDEX IX_Conversation_Patient_LastActive
        ON dbo.Conversation(patient_id, last_active_at DESC);
END
GO

-- ──────────────────────────────────────────────────────────────────
-- 5. Message — 每條訊息（LLM context 的來源）
-- ──────────────────────────────────────────────────────────────────
IF OBJECT_ID(N'dbo.Message', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.Message (
        message_id      BIGINT IDENTITY(1,1) NOT NULL PRIMARY KEY,
        conversation_id INT                NOT NULL,
        role            NVARCHAR(10)       NOT NULL,            -- user / assistant / system
        content         NVARCHAR(MAX)      NOT NULL,
        tokens          INT                NULL,
        model           NVARCHAR(50)       NULL,                -- 哪個 model 回的
        created_at      DATETIME2          NOT NULL DEFAULT SYSDATETIME(),

        CONSTRAINT FK_Message_Conversation
            FOREIGN KEY (conversation_id) REFERENCES dbo.Conversation(conversation_id)
            ON DELETE CASCADE,

        CONSTRAINT CK_Message_Role
            CHECK (role IN (N'user', N'assistant', N'system'))
    );

    -- 載入「最近 20 條」context 的熱查詢
    CREATE INDEX IX_Message_Conversation_Created
        ON dbo.Message(conversation_id, created_at DESC);
END
GO

-- ──────────────────────────────────────────────────────────────────
-- 6. AuditLog — §67/§70 合規審計
-- ──────────────────────────────────────────────────────────────────
IF OBJECT_ID(N'dbo.AuditLog', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.AuditLog (
        audit_id        BIGINT IDENTITY(1,1) NOT NULL PRIMARY KEY,
        patient_id      INT                NULL,
        action          NVARCHAR(50)       NOT NULL,            -- login / bind / query / reminder_sent
        actor           NVARCHAR(100)      NULL,                -- line_user_id / staff / system
        payload         NVARCHAR(MAX)      NULL,                -- JSON
        ip_address      NVARCHAR(45)       NULL,
        created_at      DATETIME2          NOT NULL DEFAULT SYSDATETIME(),

        CONSTRAINT FK_AuditLog_Patient
            FOREIGN KEY (patient_id) REFERENCES dbo.Patient(patient_id)
            ON DELETE SET NULL                                  -- 病患刪了審計還要留
    );

    CREATE INDEX IX_AuditLog_Created ON dbo.AuditLog(created_at DESC);
    CREATE INDEX IX_AuditLog_Patient_Action ON dbo.AuditLog(patient_id, action);
END
GO

-- ──────────────────────────────────────────────────────────────────
-- 7. Trigger: Patient.updated_at 自動更新
-- ──────────────────────────────────────────────────────────────────
IF OBJECT_ID(N'dbo.TR_Patient_Update', N'TR') IS NOT NULL
    DROP TRIGGER dbo.TR_Patient_Update;
GO

CREATE TRIGGER dbo.TR_Patient_Update
ON dbo.Patient
AFTER UPDATE
AS
BEGIN
    SET NOCOUNT ON;
    UPDATE p
       SET updated_at = SYSDATETIME()
      FROM dbo.Patient p
      INNER JOIN inserted i ON p.patient_id = i.patient_id;
END
GO

-- ──────────────────────────────────────────────────────────────────
-- 8. 種子資料（demo 用，正式環境請刪）
-- ──────────────────────────────────────────────────────────────────
IF NOT EXISTS (SELECT 1 FROM dbo.Patient WHERE patient_no = N'P0001')
BEGIN
    INSERT INTO dbo.Patient (patient_no, name, dob, id_last4, phone)
    VALUES
      (N'P0001', N'王大明', '1958-03-15', N'1234', N'0912345678'),
      (N'P0002', N'林美玉', '1972-07-22', N'5678', N'0923456789'),
      (N'P0003', N'陳志成', '1965-11-08', N'9012', N'0934567890');
END
GO

-- ──────────────────────────────────────────────────────────────────
-- 完成確認
-- ──────────────────────────────────────────────────────────────────
PRINT N'━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━';
PRINT N'HealthAgent schema 建置完成';
PRINT N'━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━';
SELECT
    t.name          AS TableName,
    p.rows          AS RowCnt,
    SUM(a.total_pages) * 8 AS SizeKB
FROM sys.tables t
INNER JOIN sys.partitions p ON t.object_id = p.object_id
INNER JOIN sys.allocation_units a ON p.partition_id = a.container_id
WHERE t.is_ms_shipped = 0 AND p.index_id IN (0, 1)
GROUP BY t.name, p.rows
ORDER BY t.name;
GO

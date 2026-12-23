-- Migration 003: PatientDocument table for per-patient RAG
-- Run once against .\SQLEXPRESS (Windows auth)

IF NOT EXISTS (
    SELECT 1 FROM INFORMATION_SCHEMA.TABLES
    WHERE TABLE_NAME = 'PatientDocument'
)
BEGIN
    CREATE TABLE PatientDocument (
        doc_id       INT IDENTITY(1,1) PRIMARY KEY,
        patient_id   INT           NOT NULL REFERENCES Patient(patient_id) ON DELETE CASCADE,
        title        NVARCHAR(200) NOT NULL,
        doc_type     NVARCHAR(50)  NOT NULL
                         CONSTRAINT CK_PatDoc_type
                         CHECK (doc_type IN ('medical_order','lab_result','discharge_summary','clinical_note','other')),
        content      NVARCHAR(MAX) NOT NULL,
        created_by   INT           REFERENCES Users(user_id) ON DELETE SET NULL,
        created_at   DATETIME      NOT NULL DEFAULT SYSDATETIME(),
        updated_at   DATETIME      NOT NULL DEFAULT SYSDATETIME()
    );

    CREATE INDEX IX_PatientDocument_patient ON PatientDocument(patient_id);
    PRINT 'PatientDocument table created.';
END
ELSE
    PRINT 'PatientDocument table already exists — skipped.';

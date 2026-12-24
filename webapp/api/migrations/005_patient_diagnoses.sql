-- Migration 005: PatientDiagnosis table for ICD-10 diagnosis tracking
-- Run once against .\SQLEXPRESS (Windows auth)

IF OBJECT_ID(N'dbo.PatientDiagnosis', N'U') IS NULL
BEGIN
    CREATE TABLE PatientDiagnosis (
        dx_id         INT IDENTITY(1,1) PRIMARY KEY,
        patient_id    INT           NOT NULL REFERENCES Patient(patient_id) ON DELETE CASCADE,
        icd10_code    NVARCHAR(10)  NOT NULL,
        icd10_desc    NVARCHAR(200) NOT NULL,
        dx_type       NVARCHAR(20)  NOT NULL DEFAULT 'active'
                          CONSTRAINT CK_PatDx_type
                          CHECK (dx_type IN ('active', 'resolved', 'suspected', 'history')),
        onset_date    DATE          NULL,
        resolved_date DATE          NULL,
        notes         NVARCHAR(500) NULL,
        recorded_by   INT           NULL REFERENCES Users(user_id) ON DELETE SET NULL,
        created_at    DATETIME      NOT NULL DEFAULT SYSDATETIME(),
        updated_at    DATETIME      NOT NULL DEFAULT SYSDATETIME()
    );

    CREATE INDEX IX_PatientDiagnosis_patient ON PatientDiagnosis(patient_id);
    PRINT 'PatientDiagnosis table created.';
END
ELSE
    PRINT 'PatientDiagnosis table already exists — skipped.';

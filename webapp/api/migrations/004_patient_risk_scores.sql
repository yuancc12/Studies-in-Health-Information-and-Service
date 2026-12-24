-- Migration 004: PatientRiskScore table for per-patient hospitalization risk assessments
-- Run once against .\SQLEXPRESS (Windows auth)

IF NOT EXISTS (
    SELECT 1 FROM INFORMATION_SCHEMA.TABLES
    WHERE TABLE_NAME = 'PatientRiskScore'
)
BEGIN
    CREATE TABLE PatientRiskScore (
        score_id       INT IDENTITY(1,1) PRIMARY KEY,
        patient_id     INT            NOT NULL REFERENCES Patient(patient_id) ON DELETE CASCADE,
        computed_by    INT            NULL REFERENCES Users(user_id) ON DELETE SET NULL,
        risk_score     FLOAT          NOT NULL,
        tier           NVARCHAR(10)   NOT NULL
                           CONSTRAINT CK_PRS_tier CHECK (tier IN ('high','medium','low')),
        sensitivity    FLOAT          NOT NULL DEFAULT 0.80,
        feature_values NVARCHAR(MAX)  NULL,
        drivers        NVARCHAR(MAX)  NULL,
        created_at     DATETIME       NOT NULL DEFAULT SYSDATETIME()
    );

    CREATE INDEX IX_PatientRiskScore_patient ON PatientRiskScore(patient_id);
    PRINT 'PatientRiskScore table created.';
END
ELSE
    PRINT 'PatientRiskScore table already exists — skipped.';

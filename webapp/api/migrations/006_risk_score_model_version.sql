-- Migration 006: Add model_version to PatientRiskScore
-- Allows traceability of which model artifact produced each score

IF NOT EXISTS (
    SELECT 1 FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_NAME = 'PatientRiskScore' AND COLUMN_NAME = 'model_version'
)
BEGIN
    ALTER TABLE dbo.PatientRiskScore
        ADD model_version VARCHAR(64) NOT NULL
            CONSTRAINT DF_PRS_model_version DEFAULT 'unknown';

    -- Backfill existing rows to mark them as pre-versioning
    UPDATE dbo.PatientRiskScore SET model_version = 'pre-006' WHERE model_version = 'unknown';

    PRINT 'model_version column added to PatientRiskScore.';
END
ELSE
    PRINT 'model_version column already exists — skipped.';

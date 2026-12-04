-- Load the GLEIF golden-copy full CSV into the published 10-field schema.
-- Run by the `load` step. `all_varchar=true` avoids type-inference surprises across
-- the ~200 golden-copy columns; only the two dates are cast. The [1:10] slice turns
-- the ISO timestamps into plain calendar dates. Normalisation is deliberately light:
-- these are the official register's own values, passed through verbatim.
--
-- The extract step does not clear build/gleif_src, so after a new day's publish the
-- previous CSV is still there. Each file is named for its publish date and time
-- (20261204-0000-gleif-goldencopy-lei2-golden-copy.csv), so the greatest name is the
-- newest, and only that file is read.
SET VARIABLE gleif_csv = (SELECT max(file) FROM glob('build/gleif_src/*.csv'));

CREATE OR REPLACE TABLE gleif AS
  SELECT
    "LEI"                                    AS lei,
    "Entity.LegalName"                       AS legal_name,
    "Entity.LegalAddress.Country"            AS country,
    "Entity.LegalAddress.City"               AS city,
    "Entity.LegalJurisdiction"               AS jurisdiction,
    "Entity.LegalForm.EntityLegalFormCode"   AS legal_form,
    "Entity.EntityStatus"                    AS entity_status,
    "Registration.RegistrationStatus"        AS registration_status,
    TRY_CAST("Registration.InitialRegistrationDate"[1:10] AS DATE) AS initial_registration,
    TRY_CAST("Registration.NextRenewalDate"[1:10]         AS DATE) AS next_renewal
  FROM read_csv(getvariable('gleif_csv'), header = true, all_varchar = true,
                quote = '"', escape = '"');

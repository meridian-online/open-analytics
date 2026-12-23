-- How many filers the company-only rule kept and dropped in this build, each dropped
-- filer counted once, at the first clause it fails. Counts only: no name or CIK.
SELECT * FROM submissions_counts;

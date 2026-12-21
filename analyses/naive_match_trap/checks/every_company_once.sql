SELECT c.cik, count(o.cik) AS outcomes, count(DISTINCT o.rule_number) AS rules
FROM listed_companies c
LEFT JOIN company_outcomes o USING (cik)
GROUP BY c.cik
HAVING count(o.cik) <> 4 OR count(DISTINCT o.rule_number) <> 4;

SELECT t.name AS technician, to_char(s.start_at, 'HH24:MI') AS slot,
       c.name AS customer, s.outcome, s.reason
FROM schedule s
JOIN technicians t ON t.id = s.tech_id
JOIN customers c ON c.id = s.customer_id
WHERE s.day = (now() AT TIME ZONE 'Asia/Kolkata')::date + 1
  AND NOT s.hold
ORDER BY t.id, s.start_at;

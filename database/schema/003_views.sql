SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
GO

CREATE OR ALTER VIEW dbo.v_SpaceStatus AS
SELECT a.area_id, a.area_code, a.area_name, a.is_enabled AS area_enabled,
       s.space_id, s.code, s.space_type, s.service_state, p.record_id,
       CONVERT(bit, CASE WHEN p.record_id IS NULL THEN 0 ELSE 1 END) AS occupied,
       CONVERT(bit, CASE WHEN a.is_enabled = 1 AND s.service_state = 'OPEN'
                          AND p.record_id IS NULL THEN 1 ELSE 0 END) AS is_available
FROM dbo.Space AS s
JOIN dbo.ParkingArea AS a ON a.area_id = s.area_id
LEFT JOIN dbo.ParkingRecord AS p ON p.space_id = s.space_id AND p.exited_at IS NULL;
GO

CREATE OR ALTER VIEW dbo.v_CurrentParking AS
SELECT p.record_id, p.vehicle_id, v.plate, p.space_id, s.area_id, s.code,
       p.entered_at, p.entered_by, p.rule_id, p.card_id
FROM dbo.ParkingRecord AS p
JOIN dbo.Vehicle AS v ON v.vehicle_id = p.vehicle_id
JOIN dbo.Space AS s ON s.space_id = p.space_id
WHERE p.exited_at IS NULL;
GO

CREATE OR ALTER VIEW dbo.v_DailyRevenue AS
SELECT CONVERT(date, paid_at) AS revenue_date,
       SUM(CASE WHEN record_id IS NOT NULL THEN amount ELSE 0 END) AS parking_revenue,
       SUM(CASE WHEN term_id IS NOT NULL THEN amount ELSE 0 END) AS card_revenue,
       SUM(amount) AS total_revenue, COUNT_BIG(*) AS payment_count
FROM dbo.Payment
GROUP BY CONVERT(date, paid_at);
GO

-- 有效期为左闭右开，返回当前覆盖的权益期，不把未来续期提前计入。
CREATE OR ALTER VIEW dbo.v_ActiveMonthlyCard AS
SELECT c.card_id, c.vehicle_id, v.plate, t.term_id, t.package_id, t.valid_from, t.valid_until
FROM dbo.MonthlyCard AS c
JOIN dbo.Vehicle AS v ON v.vehicle_id = c.vehicle_id
JOIN dbo.CardTerm AS t ON t.card_id = c.card_id
CROSS JOIN (SELECT dbo.fn_LocalNow() AS local_time) AS clock
WHERE t.valid_from <= clock.local_time AND t.valid_until > clock.local_time
  AND (c.disabled_at IS NULL OR c.disabled_at > clock.local_time);
GO

CREATE OR ALTER VIEW dbo.v_AreaUsage AS
WITH counts AS (
    SELECT a.area_id, a.area_code, a.area_name, COUNT(s.space_id) AS total_count,
           COUNT(CASE WHEN s.is_available = 1 THEN 1 END) AS available_count,
           COUNT(CASE WHEN s.occupied = 1 THEN 1 END) AS occupied_count,
           COUNT(CASE WHEN s.area_enabled = 1 AND s.service_state = 'OPEN' THEN 1 END) AS open_count,
           COUNT(CASE WHEN s.area_enabled = 1 AND s.service_state = 'OPEN'
                       AND s.occupied = 1 THEN 1 END) AS used_open_count
    FROM dbo.ParkingArea AS a
    LEFT JOIN dbo.v_SpaceStatus AS s ON s.area_id = a.area_id
    GROUP BY a.area_id, a.area_code, a.area_name
)
SELECT area_id, area_code, area_name, total_count, open_count, available_count, occupied_count,
       CONVERT(decimal(5,2), 100.0 * used_open_count / NULLIF(open_count,0)) AS usage_percent
FROM counts;
GO

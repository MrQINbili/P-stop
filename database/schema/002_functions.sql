SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
GO

-- 郑州使用 UTC+8。先截断，再转整秒，避免向上舍入跨越免费边界。
CREATE OR ALTER FUNCTION dbo.fn_LocalNow()
RETURNS datetime2(0)
AS
BEGIN
    RETURN DATEADD(hour, 8, DATETRUNC(second, SYSUTCDATETIME()));
END;
GO

CREATE OR ALTER FUNCTION dbo.fn_IsMonthlyCardValid(@card_id int, @at datetime2(0))
RETURNS bit
AS
BEGIN
    IF EXISTS (
        SELECT 1 FROM dbo.MonthlyCard AS c
        JOIN dbo.CardTerm AS t ON t.card_id = c.card_id
        WHERE c.card_id = @card_id AND t.valid_from <= @at AND @at < t.valid_until
          AND (c.disabled_at IS NULL OR @at < c.disabled_at)
    ) RETURN 1;
    RETURN 0;
END;
GO

-- 时间参数按整秒传入。无效记录返回 NULL，调用方必须拒绝结算。
CREATE OR ALTER FUNCTION dbo.fn_CalculateParkingFee(
    @rule_id int, @entered_at datetime2(0), @exited_at datetime2(0)
)
RETURNS decimal(12,2)
AS
BEGIN
    DECLARE @seconds bigint = DATEDIFF_BIG(second, @entered_at, @exited_at);
    IF @seconds IS NULL OR @seconds < 0 RETURN NULL;

    DECLARE @free bigint, @first bigint, @step bigint, @period bigint,
            @start_fee decimal(12,2), @unit_fee decimal(12,2), @cap decimal(12,2);
    SELECT @free = CONVERT(bigint, free_minutes) * 60,
           @first = CONVERT(bigint, first_minutes) * 60,
           @step = CONVERT(bigint, step_minutes) * 60,
           @period = CONVERT(bigint, cap_minutes) * 60,
           @start_fee = first_fee, @unit_fee = step_fee, @cap = cap_fee
    FROM dbo.ChargingRule WHERE rule_id = @rule_id;
    IF @period IS NULL RETURN NULL;
    IF @seconds <= @free RETURN 0;

    -- 首周期独享免费门槛和起步价。其后按整周期及尾段直接计算。
    DECLARE @initial bigint = CASE WHEN @seconds < @period THEN @seconds ELSE @period END;
    DECLARE @extra bigint = CASE WHEN @initial > @first THEN @initial - @first ELSE 0 END;
    DECLARE @remaining bigint = @seconds - @initial;
    DECLARE @first_cost decimal(32,2) = @start_fee + ((@extra + @step - 1) / @step) * @unit_fee;
    DECLARE @full_cost decimal(32,2) = ((@period + @step - 1) / @step) * @unit_fee;
    DECLARE @tail_cost decimal(32,2) = ((@remaining % @period + @step - 1) / @step) * @unit_fee;
    DECLARE @full_capped decimal(12,2) = CASE WHEN @full_cost > @cap THEN @cap ELSE @full_cost END;
    RETURN TRY_CONVERT(decimal(12,2),
        CASE WHEN @first_cost > @cap THEN @cap ELSE @first_cost END
        + (@remaining / @period) * @full_capped
        + CASE WHEN @tail_cost > @cap THEN @cap ELSE @tail_cost END);
END;
GO

-- 只为在场记录报价。权益期由月卡过程串行追加，不得重叠。
-- 汇总停车区间与各期的交集，再对剩余秒数计费，免费门槛只判断一次。
CREATE OR ALTER FUNCTION dbo.fn_ParkingQuote(@record_id int, @at datetime2(0))
RETURNS TABLE
AS RETURN (
    SELECT p.record_id, @at AS quoted_at, span.total_seconds, cover.covered_seconds,
           span.total_seconds - cover.covered_seconds AS billable_seconds,
           dbo.fn_CalculateParkingFee(p.rule_id, p.entered_at, @at) AS gross_fee,
           dbo.fn_CalculateParkingFee(p.rule_id,
               DATEADD(second, CONVERT(int,cover.covered_seconds % 86400),
               DATEADD(day, CONVERT(int,cover.covered_seconds / 86400), p.entered_at)), @at) AS amount_due
    FROM dbo.ParkingRecord AS p
    CROSS APPLY (SELECT DATEDIFF_BIG(second, p.entered_at, @at) AS total_seconds) AS span
    CROSS APPLY (
        SELECT COALESCE(SUM(DATEDIFF_BIG(second, bounds.start_at, bounds.end_at)),0) AS covered_seconds
        FROM dbo.MonthlyCard AS c
        JOIN dbo.CardTerm AS t ON t.card_id = c.card_id
        CROSS APPLY (SELECT GREATEST(p.entered_at,t.valid_from) AS start_at,
                            LEAST(@at,t.valid_until,c.disabled_at) AS end_at) AS bounds
        WHERE p.card_id IS NOT NULL AND c.vehicle_id = p.vehicle_id
          AND bounds.start_at < bounds.end_at
    ) AS cover
    WHERE p.record_id = @record_id AND p.exited_at IS NULL AND @at >= p.entered_at
);
GO

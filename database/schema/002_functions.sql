SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
GO

CREATE OR ALTER FUNCTION dbo.fn_LocalNow()
RETURNS datetime2(0)
AS
BEGIN
    RETURN DATEADD(hour, 8, DATETRUNC(second, SYSUTCDATETIME()));
END;
GO

-- 返回批准后的学籍状态。NULL 表示从当前状态不能提出这类申请。
CREATE OR ALTER FUNCTION dbo.fn_NextStatus(@current_status varchar(16), @change_type varchar(20))
RETURNS varchar(16)
AS
BEGIN
    RETURN CASE
        WHEN @current_status = 'ACTIVE' AND @change_type IN ('TRANSFER_MAJOR','TRANSFER_CLASS') THEN 'ACTIVE'
        WHEN @current_status = 'ACTIVE' AND @change_type = 'SUSPEND' THEN 'SUSPENDED'
        WHEN @current_status = 'SUSPENDED' AND @change_type = 'RESUME' THEN 'ACTIVE'
        WHEN @current_status IN ('ACTIVE','SUSPENDED') AND @change_type = 'WITHDRAW' THEN 'WITHDRAWN'
        WHEN @current_status = 'ACTIVE' AND @change_type = 'GRADUATE' THEN 'GRADUATED'
    END;
END;
GO

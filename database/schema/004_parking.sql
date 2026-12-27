SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
GO

-- 操作员由已认证的后端会话传入。按区域、车位、车辆的顺序复核。
CREATE OR ALTER PROCEDURE dbo.usp_VehicleEntry
    @plate nvarchar(4000),
    @space_id int,
    @operator_id int,
    @type_id int = NULL,
    @record_id int = NULL OUTPUT
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @outer_tran int = @@TRANCOUNT, @area_id int, @vehicle_id int,
            @known_type int, @rule_id int, @card_id int, @now datetime2(0);
    SET @record_id = NULL;
    IF @outer_tran = 0 SET XACT_ABORT ON;
    BEGIN TRY
        IF @outer_tran = 0 BEGIN TRANSACTION;
        ELSE SAVE TRANSACTION VehicleEntry;

        IF NOT EXISTS (
            SELECT 1 FROM dbo.SysUser AS u WITH (HOLDLOCK)
            JOIN dbo.[Role] AS r WITH (HOLDLOCK) ON r.role_id = u.role_id
            WHERE u.user_id = @operator_id AND u.is_enabled = 1
              AND r.role_code IN ('ADMIN','CASHIER')
        ) THROW 51400, N'需要启用的管理员或收费员账号。', 1;

        SET @plate = UPPER(REPLACE(REPLACE(@plate,N' ',N''),N'　',N''));
        IF @plate IS NULL OR DATALENGTH(@plate) NOT BETWEEN 2 AND 40
           OR @plate LIKE N'%[' + NCHAR(9) + NCHAR(10) + NCHAR(13) + N']%'
            THROW 51406, N'请核对车牌长度和空白字符。', 1;
        SELECT @area_id = area_id FROM dbo.Space WHERE space_id = @space_id;
        IF NOT EXISTS (SELECT 1 FROM dbo.ParkingArea WITH (HOLDLOCK)
                       WHERE area_id = @area_id AND is_enabled = 1)
           OR NOT EXISTS (SELECT 1 FROM dbo.Space WITH (UPDLOCK,HOLDLOCK)
                          WHERE space_id = @space_id AND area_id = @area_id AND service_state = 'OPEN')
            THROW 51402, N'车位不存在、维修中或所属区域已停用。', 1;

        SELECT @vehicle_id = vehicle_id, @known_type = type_id
        FROM dbo.Vehicle WITH (UPDLOCK,HOLDLOCK) WHERE plate = @plate;
        IF @vehicle_id IS NULL
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM dbo.VehicleType WHERE type_id = @type_id)
                THROW 51407, N'新车需要指定有效的计费车型。', 1;
            INSERT dbo.Vehicle(type_id, plate) VALUES (@type_id, @plate);
            SET @vehicle_id = SCOPE_IDENTITY();
        END
        ELSE
        BEGIN
            IF @type_id IS NOT NULL AND @known_type <> @type_id
                THROW 51407, N'车型与现有档案不符。', 1;
            SET @type_id = @known_type;
        END;

        IF EXISTS (SELECT 1 FROM dbo.ParkingRecord WHERE vehicle_id = @vehicle_id AND exited_at IS NULL)
            THROW 51401, N'该车已有在场记录。', 1;
        IF EXISTS (SELECT 1 FROM dbo.ParkingRecord WHERE space_id = @space_id AND exited_at IS NULL)
            THROW 51403, N'车位已占用，请重新选位。', 1;

        SET @now = dbo.fn_LocalNow();
        SELECT TOP (1) @rule_id = rule_id FROM dbo.ChargingRule WITH (HOLDLOCK)
        WHERE type_id = @type_id AND effective_at <= @now ORDER BY effective_at DESC;
        IF @rule_id IS NULL THROW 51408, N'该车型缺少生效的收费规则。', 1;
        SELECT @card_id = card_id FROM dbo.MonthlyCard WITH (HOLDLOCK)
        WHERE vehicle_id = @vehicle_id AND disabled_at IS NULL
          AND dbo.fn_IsMonthlyCardValid(card_id, @now) = 1;

        INSERT dbo.ParkingRecord(vehicle_id, space_id, rule_id, card_id, entered_at, entered_by)
        VALUES (@vehicle_id,@space_id,@rule_id,@card_id,@now,@operator_id);
        SET @record_id = SCOPE_IDENTITY();
        INSERT dbo.OperationLog(user_id, occurred_at, action_code, target_type, target_id, detail)
        VALUES (@operator_id,@now,'ENTRY','ParkingRecord',@record_id,CONCAT(N'入场，车位编号 ID ',@space_id));
        IF @outer_tran = 0 COMMIT TRANSACTION;
        SELECT @record_id AS record_id, @now AS entered_at, @rule_id AS rule_id, @card_id AS card_id;
    END TRY
    BEGIN CATCH
        IF @outer_tran = 0 AND XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        ELSE IF @outer_tran > 0 AND XACT_STATE() = 1 ROLLBACK TRANSACTION VehicleEntry;
        THROW;
    END CATCH;
END;
GO

CREATE OR ALTER PROCEDURE dbo.usp_VehicleExit
    @record_id int,
    @operator_id int,
    @expected_amount decimal(12,2),
    @channel varchar(16) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @outer_tran int = @@TRANCOUNT, @vehicle_id int, @now datetime2(0),
            @exited_at datetime2(0), @gross decimal(12,2), @due decimal(12,2);
    IF @outer_tran = 0 SET XACT_ABORT ON;
    BEGIN TRY
        IF @outer_tran = 0 BEGIN TRANSACTION;
        ELSE SAVE TRANSACTION VehicleExit;
        IF NOT EXISTS (
            SELECT 1 FROM dbo.SysUser AS u WITH (HOLDLOCK)
            JOIN dbo.[Role] AS r WITH (HOLDLOCK) ON r.role_id = u.role_id
            WHERE u.user_id = @operator_id AND u.is_enabled = 1
              AND r.role_code IN ('ADMIN','CASHIER')
        ) THROW 51400, N'需要启用的管理员或收费员账号。', 1;

        SELECT @vehicle_id = vehicle_id, @exited_at = exited_at
        FROM dbo.ParkingRecord WITH (UPDLOCK,HOLDLOCK) WHERE record_id = @record_id;
        IF @vehicle_id IS NULL THROW 51409, N'停车记录不存在。', 1;

        -- 只结算一次。客户端超时重试时返回同一笔历史结果。
        IF @exited_at IS NULL
        BEGIN
            -- 锁定可能影响本次报价的月卡及续期，直到收款与放行一起提交。
            DECLARE @card_count bigint;
            SELECT @card_count = COUNT_BIG(*) FROM dbo.MonthlyCard AS c WITH (HOLDLOCK)
            LEFT JOIN dbo.CardTerm AS t WITH (HOLDLOCK) ON t.card_id = c.card_id
            WHERE c.vehicle_id = @vehicle_id;
            SET @now = dbo.fn_LocalNow();
            SELECT @gross = gross_fee, @due = amount_due FROM dbo.fn_ParkingQuote(@record_id,@now);
            IF @gross IS NULL OR @due IS NULL OR @expected_amount IS NULL OR @expected_amount <> @due
                THROW 51404, N'金额已变化或无法计费，请重新核对报价与实收。', 1;
            IF (@due > 0 AND (@channel IS NULL OR @channel NOT IN ('CASH','WECHAT','ALIPAY')))
               OR (@due = 0 AND @channel IS NOT NULL)
                THROW 51405, N'请核对收款渠道，免费出场无需渠道。', 1;

            UPDATE dbo.ParkingRecord SET exited_at = @now, exited_by = @operator_id,
                gross_fee = @gross, amount_due = @due WHERE record_id = @record_id AND exited_at IS NULL;
            IF @due > 0
                INSERT dbo.Payment(record_id, amount, channel, paid_at, collected_by)
                VALUES (@record_id,@due,@channel,@now,@operator_id);
            INSERT dbo.OperationLog(user_id, occurred_at, action_code, target_type, target_id, detail)
            VALUES (@operator_id,@now,'EXIT','ParkingRecord',@record_id,CONCAT(N'出场，应收 ',@due,N' 元'));
        END;
        IF @outer_tran = 0 COMMIT TRANSACTION;
        SELECT p.record_id, p.exited_at, p.gross_fee, p.amount_due, x.payment_id, x.channel
        FROM dbo.ParkingRecord AS p LEFT JOIN dbo.Payment AS x ON x.record_id = p.record_id
        WHERE p.record_id = @record_id;
    END TRY
    BEGIN CATCH
        IF @outer_tran = 0 AND XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        ELSE IF @outer_tran > 0 AND XACT_STATE() = 1 ROLLBACK TRANSACTION VehicleExit;
        THROW;
    END CATCH;
END;
GO

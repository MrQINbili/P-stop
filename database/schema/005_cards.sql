-- 依赖 001_parking.sql 和 002_functions.sql。仅授予后端开卡、续费、停用三个入口的执行权限。
-- @operator_id 来自已认证的后端会话。线下收款结果不明时先核对流水，不自动重试。
SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
GO

-- 内部共用过程。开卡只传车辆，续费只传卡号和报价时的最后一期编号。
CREATE OR ALTER PROCEDURE dbo.usp_WriteCardTerm
    @vehicle_id int,
    @card_id int,
    @expected_term_id int,
    @package_id int,
    @confirmed_amount decimal(12,2),
    @channel varchar(16),
    @operator_id int
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @outer_tran int = @@TRANCOUNT, @type_id int, @months int,
            @price decimal(12,2), @now datetime2(0), @start datetime2(0),
            @end_at datetime2(0), @last_term int, @term_id int, @payment_id int,
            @kind varchar(8) = CASE WHEN @card_id IS NULL THEN 'ISSUE' ELSE 'RENEW' END;
    IF @outer_tran = 0 SET XACT_ABORT ON;

    BEGIN TRY
        IF @outer_tran = 0 BEGIN TRANSACTION;
        ELSE SAVE TRANSACTION WriteCardTerm;

        IF NOT EXISTS (
            SELECT 1 FROM dbo.SysUser AS u WITH (HOLDLOCK)
            JOIN dbo.[Role] AS r WITH (HOLDLOCK) ON r.role_id = u.role_id
            WHERE u.user_id = @operator_id AND u.is_enabled = 1
              AND r.role_code IN ('ADMIN','CASHIER')
        ) THROW 51500, N'需要启用的管理员或收费员账号。', 1;
        IF @channel IS NULL OR @channel NOT IN ('CASH','WECHAT','ALIPAY')
            THROW 51501, N'请核对线下收款渠道。', 1;

        IF @kind = 'RENEW'
        BEGIN
            IF @vehicle_id IS NOT NULL OR @expected_term_id IS NULL
                THROW 51502, N'续费需提供卡号和核价时的最后一期编号。', 1;
            SELECT @vehicle_id = vehicle_id FROM dbo.MonthlyCard WHERE card_id = @card_id;
        END;
        ELSE IF @vehicle_id IS NULL OR @expected_term_id IS NOT NULL
            THROW 51502, N'请核对开卡车辆或续费卡号。', 1;

        -- 同一车辆的开卡与续费串行，读卡后再次核实状态。
        SELECT @type_id = type_id FROM dbo.Vehicle WITH (UPDLOCK, HOLDLOCK)
        WHERE vehicle_id = @vehicle_id;
        IF @type_id IS NULL THROW 51503, N'找不到对应车辆。', 1;

        SELECT @months = months, @price = price
        FROM dbo.CardPackage WITH (HOLDLOCK)
        WHERE package_id = @package_id AND type_id = @type_id AND is_enabled = 1;
        IF @price IS NULL THROW 51504, N'套餐不存在、已下架或车型不符。', 1;
        IF @confirmed_amount IS NULL OR @confirmed_amount <> @price
            THROW 51505, N'实收与套餐价格不一致，请重新核对。', 1;

        IF @kind = 'ISSUE'
        BEGIN
            IF EXISTS (SELECT 1 FROM dbo.MonthlyCard WITH (UPDLOCK, HOLDLOCK)
                       WHERE vehicle_id = @vehicle_id AND disabled_at IS NULL)
                THROW 51506, N'该车辆已有未停用月卡，请核对原卡。', 1;
            INSERT dbo.MonthlyCard(vehicle_id) VALUES (@vehicle_id);
            SET @card_id = SCOPE_IDENTITY();
        END;
        ELSE
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM dbo.MonthlyCard WITH (UPDLOCK, HOLDLOCK)
                           WHERE card_id = @card_id AND vehicle_id = @vehicle_id AND disabled_at IS NULL)
                THROW 51507, N'月卡已停用或绑定车辆已变化。', 1;
            SELECT TOP (1) @last_term = term_id, @start = valid_until
            FROM dbo.CardTerm WITH (UPDLOCK, HOLDLOCK)
            WHERE card_id = @card_id ORDER BY valid_until DESC, term_id DESC;
            IF @last_term IS NULL OR @last_term <> @expected_term_id
                THROW 51508, N'月卡权益已变化，请先核对最新权益和收款流水。', 1;
        END;

        SET @now = dbo.fn_LocalNow();
        IF @start IS NULL OR @start < @now SET @start = @now;
        SET @end_at = DATEADD(month, @months, @start);
        INSERT dbo.CardTerm(card_id, package_id, term_kind, valid_from, valid_until, handled_by)
        VALUES (@card_id, @package_id, @kind, @start, @end_at, @operator_id);
        SET @term_id = SCOPE_IDENTITY();
        INSERT dbo.Payment(term_id, amount, channel, paid_at, collected_by)
        VALUES (@term_id, @price, @channel, @now, @operator_id);
        SET @payment_id = SCOPE_IDENTITY();
        INSERT dbo.OperationLog(user_id, occurred_at, action_code, target_type, target_id, detail)
        VALUES (@operator_id, @now, CONCAT('CARD_', @kind), 'CardTerm', @term_id,
                CONCAT(N'月卡编号 ', @card_id, N'，收款流水 ', @payment_id));

        IF @outer_tran = 0 COMMIT TRANSACTION;
        SELECT @card_id AS card_id, @term_id AS term_id, @start AS valid_from,
               @end_at AS valid_until, @price AS amount, @payment_id AS payment_id;
    END TRY
    BEGIN CATCH
        IF @outer_tran = 0 AND XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        ELSE IF @outer_tran > 0 AND XACT_STATE() = 1 ROLLBACK TRANSACTION WriteCardTerm;
        THROW;
    END CATCH;
END;
GO

CREATE OR ALTER PROCEDURE dbo.usp_IssueMonthlyCard
    @vehicle_id int,
    @package_id int,
    @confirmed_amount decimal(12,2),
    @channel varchar(16),
    @operator_id int
AS
BEGIN
    EXEC dbo.usp_WriteCardTerm @vehicle_id, NULL, NULL, @package_id, @confirmed_amount, @channel, @operator_id;
END;
GO

CREATE OR ALTER PROCEDURE dbo.usp_RenewMonthlyCard
    @card_id int,
    @expected_term_id int,
    @package_id int,
    @confirmed_amount decimal(12,2),
    @channel varchar(16),
    @operator_id int
AS
BEGIN
    EXEC dbo.usp_WriteCardTerm NULL, @card_id, @expected_term_id, @package_id, @confirmed_amount, @channel, @operator_id;
END;
GO

CREATE OR ALTER PROCEDURE dbo.usp_DisableMonthlyCard
    @card_id int,
    @operator_id int
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @outer_tran int = @@TRANCOUNT, @now datetime2(0);
    IF @outer_tran = 0 SET XACT_ABORT ON;
    BEGIN TRY
        IF @outer_tran = 0 BEGIN TRANSACTION;
        ELSE SAVE TRANSACTION DisableCard;

        IF NOT EXISTS (
            SELECT 1 FROM dbo.SysUser AS u WITH (HOLDLOCK)
            JOIN dbo.[Role] AS r WITH (HOLDLOCK) ON r.role_id = u.role_id
            WHERE u.user_id = @operator_id AND u.is_enabled = 1 AND r.role_code = 'ADMIN'
        ) THROW 51509, N'停用月卡需要启用的管理员账号。', 1;
        IF NOT EXISTS (SELECT 1 FROM dbo.MonthlyCard WITH (UPDLOCK, HOLDLOCK)
                       WHERE card_id = @card_id AND disabled_at IS NULL)
            THROW 51510, N'月卡不存在或已停用。', 1;

        SET @now = dbo.fn_LocalNow();
        UPDATE dbo.MonthlyCard SET disabled_at = @now, disabled_by = @operator_id
        WHERE card_id = @card_id;
        INSERT dbo.OperationLog(user_id, occurred_at, action_code, target_type, target_id, detail)
        VALUES (@operator_id, @now, 'CARD_DISABLE', 'MonthlyCard', @card_id, N'管理员停用月卡，保留权益与收款历史');

        IF @outer_tran = 0 COMMIT TRANSACTION;
        SELECT @card_id AS card_id, @now AS disabled_at;
    END TRY
    BEGIN CATCH
        IF @outer_tran = 0 AND XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        ELSE IF @outer_tran > 0 AND XACT_STATE() = 1 ROLLBACK TRANSACTION DisableCard;
        THROW;
    END CATCH;
END;
GO

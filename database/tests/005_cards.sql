-- 仅在独立空测试库安装 001 至 005 后整批执行。合成数据仅用于边界测试，回滚不恢复自增序号。
SET NOCOUNT ON;
SET ANSI_NULLS ON;
SET ANSI_PADDING ON;
SET ANSI_WARNINGS ON;
SET ARITHABORT ON;
SET CONCAT_NULL_YIELDS_NULL ON;
SET QUOTED_IDENTIFIER ON;
SET NUMERIC_ROUNDABORT OFF;

IF DB_ID() <= 4 OR @@TRANCOUNT <> 0 OR EXISTS (SELECT 1 FROM dbo.[Role])
    THROW 51550, N'请选择已安装表和过程的空白实训库，使用新会话运行。', 1;

-- 允许预期业务拒绝回到调用前的保存点，测试结束再撤销整个事务。
SET XACT_ABORT OFF;
BEGIN TRY
    BEGIN TRANSACTION;
    DECLARE @admin int, @cashier int, @role int, @type int, @vehicle int, @package int,
            @card int, @first int, @last int, @start datetime2(0), @until datetime2(0),
            @now datetime2(0), @disabled_at datetime2(0);
    INSERT dbo.[Role](role_code, role_name) VALUES ('ADMIN',N'测试管理员');
    SET @role = SCOPE_IDENTITY();
    INSERT dbo.SysUser(role_id, username, password_hash, display_name, is_enabled)
        VALUES (@role,N'card-test-admin','invalid-for-login',N'测试管理员',1);
    SET @admin = SCOPE_IDENTITY();
    INSERT dbo.[Role](role_code, role_name) VALUES ('CASHIER',N'测试收费员');
    SET @role = SCOPE_IDENTITY();
    INSERT dbo.SysUser(role_id, username, password_hash, display_name, is_enabled)
        VALUES (@role,N'card-test-cashier','invalid-for-login',N'测试收费员',1);
    SET @cashier = SCOPE_IDENTITY();
    INSERT dbo.VehicleType(type_name) VALUES (N'测试车型');
    SET @type = SCOPE_IDENTITY();
    INSERT dbo.Vehicle(type_id, plate) VALUES (@type,N'月卡测试甲');
    SET @vehicle = SCOPE_IDENTITY();
    INSERT dbo.CardPackage(type_id, package_name, months, price, is_enabled)
        VALUES (@type,N'仅供测试的一月套餐',1,1,1);
    SET @package = SCOPE_IDENTITY();

    BEGIN TRY
        EXEC dbo.usp_IssueMonthlyCard @vehicle, @package, 0, 'CASH', @cashier;
        THROW 51551, N'未拒绝错误的收款金额。', 1;
    END TRY
    BEGIN CATCH
        IF ERROR_NUMBER() <> 51505 THROW;
    END CATCH;
    IF EXISTS (SELECT 1 FROM dbo.MonthlyCard)
        THROW 51552, N'错误金额导致空卡残留。', 1;

    EXEC dbo.usp_IssueMonthlyCard @vehicle, @package, 1, 'CASH', @cashier;
    SELECT @card = card_id, @first = term_id, @start = valid_from, @until = valid_until
    FROM dbo.CardTerm WHERE term_kind = 'ISSUE';
    IF @card IS NULL OR @until <> DATEADD(month, 1, @start)
        OR ISNULL(dbo.fn_IsMonthlyCardValid(@card, @start),0) <> 1
        OR ISNULL(dbo.fn_IsMonthlyCardValid(@card, @until),1) <> 0
        THROW 51553, N'新卡起止时间或左闭右开边界错误。', 1;

    BEGIN TRY
        EXEC dbo.usp_IssueMonthlyCard @vehicle, @package, 1, 'CASH', @cashier;
        THROW 51554, N'未拒绝重复开卡。', 1;
    END TRY
    BEGIN CATCH
        IF ERROR_NUMBER() <> 51506 THROW;
    END CATCH;

    -- 在保存点内将测试权益整体移到过去，验证过期续费不会回填空档。
    SAVE TRANSACTION ExpiredCase;
    UPDATE dbo.CardTerm SET valid_from = DATEADD(month,-2,@start), valid_until = DATEADD(month,-1,@start)
    WHERE term_id = @first;
    SET @now = dbo.fn_LocalNow();
    EXEC dbo.usp_RenewMonthlyCard @card, @first, @package, 1, 'WECHAT', @cashier;
    IF NOT EXISTS (
        SELECT 1 FROM dbo.CardTerm AS t JOIN dbo.Payment AS p ON p.term_id = t.term_id
        WHERE t.card_id = @card AND t.term_kind = 'RENEW' AND t.valid_from = p.paid_at
          AND t.valid_from >= @now AND t.valid_until = DATEADD(month,1,t.valid_from)
    ) THROW 51555, N'过期续费未从实际办理时刻起算。', 1;
    ROLLBACK TRANSACTION ExpiredCase;

    EXEC dbo.usp_RenewMonthlyCard @card, @first, @package, 1, 'ALIPAY', @cashier;
    SELECT @last = term_id FROM dbo.CardTerm
    WHERE card_id = @card AND term_kind = 'RENEW' AND valid_from = @until
      AND valid_until = DATEADD(month,1,@until);
    IF @last IS NULL OR ISNULL(dbo.fn_IsMonthlyCardValid(@card, @until),0) <> 1
        THROW 51556, N'提前续费未从上期结束时间顺延。', 1;

    BEGIN TRY
        EXEC dbo.usp_RenewMonthlyCard @card, @first, @package, 1, 'ALIPAY', @cashier;
        THROW 51557, N'未拒绝重放旧的续费请求。', 1;
    END TRY
    BEGIN CATCH
        IF ERROR_NUMBER() <> 51508 THROW;
    END CATCH;
    BEGIN TRY
        EXEC dbo.usp_DisableMonthlyCard @card, @cashier;
        THROW 51558, N'收费员越权停用月卡。', 1;
    END TRY
    BEGIN CATCH
        IF ERROR_NUMBER() <> 51509 THROW;
    END CATCH;

    EXEC dbo.usp_DisableMonthlyCard @card, @admin;
    SELECT @disabled_at = disabled_at FROM dbo.MonthlyCard WHERE card_id = @card AND disabled_by = @admin;
    IF @disabled_at IS NULL OR ISNULL(dbo.fn_IsMonthlyCardValid(@card, @disabled_at),1) <> 0
        THROW 51559, N'停用后仍享受月卡权益。', 1;
    BEGIN TRY
        EXEC dbo.usp_RenewMonthlyCard @card, @last, @package, 1, 'CASH', @cashier;
        THROW 51560, N'未拒绝停用后的续费。', 1;
    END TRY
    BEGIN CATCH
        IF ERROR_NUMBER() <> 51507 THROW;
    END CATCH;

    IF (SELECT COUNT(*) FROM dbo.CardTerm) <> 2
       OR (SELECT COUNT(*) FROM dbo.Payment WHERE term_id IN (@first,@last) AND amount = 1 AND collected_by = @cashier) <> 2
       OR (SELECT COUNT(*) FROM dbo.OperationLog WHERE action_code IN ('CARD_ISSUE','CARD_RENEW','CARD_DISABLE')) <> 3
        THROW 51561, N'权益、成功流水和审计数量不符。', 1;
    ROLLBACK TRANSACTION;
    PRINT N'月卡测试通过，测试行已回滚。';
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;

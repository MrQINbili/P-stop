-- SQL Server 2025，建表、函数、视图及进出场过程安装后，在专用空库中独立执行。
-- 全部测试行随事务回滚，自增序号仍可能消耗。车牌、操作员及第二版费率仅为测试夹具。
SET NOCOUNT ON;
SET ANSI_NULLS ON;
SET ANSI_PADDING ON;
SET ANSI_WARNINGS ON;
SET ARITHABORT ON;
SET CONCAT_NULL_YIELDS_NULL ON;
SET QUOTED_IDENTIFIER ON;
SET NUMERIC_ROUNDABORT OFF;
SET XACT_ABORT OFF;

IF DB_ID() <= 4 OR @@TRANCOUNT <> 0 OR EXISTS (SELECT 1 FROM dbo.[Role])
    OR EXISTS (SELECT 1 FROM dbo.VehicleType) OR EXISTS (SELECT 1 FROM dbo.ParkingArea)
    THROW 51200, N'请使用独立会话，在已安装数据库对象的空白测试库中执行。', 1;

BEGIN TRY
    BEGIN TRANSACTION;
    DECLARE @role int, @user int, @area int, @space int, @spare int, @type int,
            @rule int, @next_rule int, @record int, @vehicle int, @card int, @package int,
            @now datetime2(0) = dbo.fn_LocalNow();
    IF @now IS NULL THROW 51201, N'本地时间为空。', 1;
    INSERT dbo.[Role](role_code, role_name) VALUES ('ADMIN', N'测试管理员');
    SET @role = SCOPE_IDENTITY();
    INSERT dbo.SysUser(role_id, username, password_hash, display_name, is_enabled)
        VALUES (@role, N'test-only', 'invalid-for-login', N'测试操作员', 1);
    SET @user = SCOPE_IDENTITY();
    INSERT dbo.ParkingArea(area_code, area_name, is_enabled) VALUES (N'T', N'测试区', 1);
    SET @area = SCOPE_IDENTITY();
    INSERT dbo.Space(area_id, code, space_type, service_state) VALUES (@area,N'T1',N'普通','OPEN');
    SET @space = SCOPE_IDENTITY();
    INSERT dbo.Space(area_id, code, space_type, service_state) VALUES (@area,N'T2',N'普通','REPAIR');
    SET @spare = SCOPE_IDENTITY();
    INSERT dbo.VehicleType(type_name) VALUES (N'小型临时车');
    SET @type = SCOPE_IDENTITY();
    INSERT dbo.ChargingRule(type_id, effective_at, free_minutes, first_minutes, first_fee,
                            step_minutes, step_fee, cap_minutes, cap_fee, published_by)
        VALUES (@type, DATEADD(day,-7,@now), 20,60,5,60,1,1440,28,@user);
    SET @rule = SCOPE_IDENTITY();

    -- 从午夜前十分钟起算，覆盖 13 个需求算例、零时长、倒序和缺失输入。
    DECLARE @start datetime2(0) = DATEADD(minute,-10,CONVERT(datetime2(0),CONVERT(date,@now)));
    DECLARE @cases TABLE (seconds_parked int PRIMARY KEY, expected decimal(12,2));
    INSERT @cases VALUES (0,0), (1200,0), (1201,5), (3600,5), (3601,6), (7200,6),
        (7201,7), (10800,7), (86400,28), (86401,29), (90000,29), (172800,52),
        (172801,53), (259200,76);
    IF EXISTS (SELECT 1 FROM @cases
               WHERE ISNULL(dbo.fn_CalculateParkingFee(@rule,@start,DATEADD(second,seconds_parked,@start)),-1) <> expected)
        THROW 51202, N'临停费用与临界点或跨日算例不符。', 1;
    IF dbo.fn_CalculateParkingFee(@rule,@start,DATEADD(second,-1,@start)) IS NOT NULL
       OR dbo.fn_CalculateParkingFee(@rule,@start,NULL) IS NOT NULL
       OR dbo.fn_CalculateParkingFee(NULL,@start,@start) IS NOT NULL
        THROW 51203, N'倒序或缺失输入应返回 NULL。', 1;

    UPDATE dbo.ParkingArea SET is_enabled = 0 WHERE area_id = @area;
    IF NOT EXISTS (SELECT 1 FROM dbo.v_AreaUsage WHERE area_id = @area AND open_count = 0
                   AND available_count = 0 AND usage_percent IS NULL)
        THROW 51223, N'关闭区域应无可用位，利用率未定义。', 1;
    UPDATE dbo.ParkingArea SET is_enabled = 1 WHERE area_id = @area;
    IF NOT EXISTS (SELECT 1 FROM dbo.v_SpaceStatus WHERE space_id = @spare AND is_available = 0)
        THROW 51204, N'维修车位错误显示为可用。', 1;
    UPDATE dbo.SysUser SET is_enabled = 0 WHERE user_id = @user;
    BEGIN TRY
        EXEC dbo.usp_VehicleEntry N'豫A00001',@space,@user,@type;
        THROW 51226, N'停用账号不应允许办理入场。', 1;
    END TRY
    BEGIN CATCH
        IF ERROR_NUMBER() <> 51400 THROW;
    END CATCH;
    UPDATE dbo.SysUser SET is_enabled = 1 WHERE user_id = @user;
    BEGIN TRY
        EXEC dbo.usp_VehicleEntry N'豫A00001',@spare,@user,@type;
        THROW 51205, N'维修车位不应允许入场。', 1;
    END TRY
    BEGIN CATCH
        IF ERROR_NUMBER() <> 51402 THROW;
    END CATCH;
    IF XACT_STATE() <> 1 OR @@TRANCOUNT <> 1 OR EXISTS (SELECT 1 FROM dbo.Vehicle)
        THROW 51206, N'拒绝入场时未保留外层事务或遗留车辆。', 1;

    EXEC dbo.usp_VehicleEntry N' 豫a00001 ',@space,@user,@type,@record OUTPUT;
    IF NOT EXISTS (SELECT 1 FROM dbo.v_CurrentParking WHERE record_id = @record AND plate = N'豫A00001')
        OR NOT EXISTS (SELECT 1 FROM dbo.v_SpaceStatus WHERE space_id = @space AND occupied = 1 AND is_available = 0)
        OR NOT EXISTS (SELECT 1 FROM dbo.v_AreaUsage WHERE area_id = @area AND occupied_count = 1
                       AND open_count = 1 AND total_count = 2 AND usage_percent = 100)
        THROW 51207, N'入场后的在场、车位或区域视图不正确。', 1;
    UPDATE dbo.Space SET service_state = 'OPEN' WHERE space_id = @spare;
    BEGIN TRY
        EXEC dbo.usp_VehicleEntry N'豫A00001',@spare,@user,@type;
        THROW 51208, N'同车不应重复入场。', 1;
    END TRY
    BEGIN CATCH
        IF ERROR_NUMBER() <> 51401 THROW;
    END CATCH;
    BEGIN TRY
        EXEC dbo.usp_VehicleEntry N'豫A00002',@space,@user,@type;
        THROW 51209, N'同车位不应被重复占用。', 1;
    END TRY
    BEGIN CATCH
        IF ERROR_NUMBER() <> 51403 THROW;
    END CATCH;
    IF XACT_STATE() <> 1 OR @@TRANCOUNT <> 1 OR (SELECT COUNT(*) FROM dbo.Vehicle) <> 1
        THROW 51210, N'冲突后事务或车辆档案异常。', 1;

    -- 只在测试事务中回移入场时刻，模拟等待 90 分钟；发布新价不应改变旧记录。
    UPDATE dbo.ParkingRecord SET entered_at = DATEADD(minute,-90,@now) WHERE record_id = @record;
    INSERT dbo.ChargingRule(type_id, effective_at, free_minutes, first_minutes, first_fee,
                            step_minutes, step_fee, cap_minutes, cap_fee, published_by)
        VALUES (@type, DATEADD(minute,-45,@now), 20,60,4,60,1,1440,5,@user);
    SET @next_rule = SCOPE_IDENTITY();
    -- 低上限夹具使前两天均触及封顶，再续一个计费单位。
    IF ISNULL(dbo.fn_CalculateParkingFee(@next_rule,@now,DATEADD(second,172801,@now)),-1) <> 11
        THROW 51211, N'未按配置分别封顶和续算。', 1;
    IF NOT EXISTS (SELECT 1 FROM dbo.fn_ParkingQuote(@record,@now) WHERE gross_fee = 6 AND amount_due = 6)
        OR NOT EXISTS (SELECT 1 FROM dbo.ParkingRecord WHERE record_id = @record AND rule_id = @rule)
        THROW 51212, N'在场车辆未按入场费率报价。', 1;
    BEGIN TRY
        EXEC dbo.usp_VehicleExit @record,@user,5,'CASH';
        THROW 51213, N'应拒绝过期报价。', 1;
    END TRY
    BEGIN CATCH
        IF ERROR_NUMBER() <> 51404 THROW;
    END CATCH;
    BEGIN TRY
        EXEC dbo.usp_VehicleExit @record,@user,6,NULL;
        THROW 51214, N'正额收款缺少渠道。', 1;
    END TRY
    BEGIN CATCH
        IF ERROR_NUMBER() <> 51405 THROW;
    END CATCH;
    IF XACT_STATE() <> 1 OR @@TRANCOUNT <> 1 OR EXISTS (SELECT 1 FROM dbo.Payment)
       OR NOT EXISTS (SELECT 1 FROM dbo.v_CurrentParking WHERE record_id = @record)
        THROW 51215, N'拒绝出场后应保持在场且无流水。', 1;
    EXEC dbo.usp_VehicleExit @record,@user,6,'CASH';
    DECLARE @exit datetime2(0) = (SELECT exited_at FROM dbo.ParkingRecord WHERE record_id = @record);
    EXEC dbo.usp_VehicleExit @record,@user,6,'CASH';
    IF (SELECT COUNT(*) FROM dbo.Payment) <> 1
       OR (SELECT COUNT(*) FROM dbo.OperationLog WHERE action_code = 'EXIT' AND target_id = @record) <> 1
       OR NOT EXISTS (SELECT 1 FROM dbo.Payment WHERE record_id = @record AND amount = 6 AND channel = 'CASH')
       OR NOT EXISTS (SELECT 1 FROM dbo.ParkingRecord WHERE record_id = @record AND exited_at = @exit AND amount_due = 6)
       OR EXISTS (SELECT 1 FROM dbo.v_CurrentParking)
       OR NOT EXISTS (SELECT 1 FROM dbo.v_SpaceStatus WHERE space_id = @space AND occupied = 0 AND is_available = 1)
       OR NOT EXISTS (SELECT 1 FROM dbo.v_DailyRevenue WHERE revenue_date = CONVERT(date,@exit)
                      AND parking_revenue = 6 AND card_revenue = 0 AND total_revenue = 6)
        THROW 51216, N'付费、重试、释放车位或日收入异常。', 1;

    -- 同车可再次入场，使用新费率。短停放行不能产生收款。
    EXEC dbo.usp_VehicleEntry N'豫A00001',@space,@user,NULL,@record OUTPUT;
    IF NOT EXISTS (SELECT 1 FROM dbo.ParkingRecord WHERE record_id = @record AND rule_id = @next_rule)
        THROW 51217, N'再次入场没有使用最新费率。', 1;
    BEGIN TRY
        EXEC dbo.usp_VehicleExit @record,@user,0,'CASH';
        THROW 51218, N'免费记录不应附带收款渠道。', 1;
    END TRY
    BEGIN CATCH
        IF ERROR_NUMBER() <> 51405 THROW;
    END CATCH;
    IF XACT_STATE() <> 1 OR @@TRANCOUNT <> 1 THROW 51219, N'业务异常破坏外层事务。', 1;
    EXEC dbo.usp_VehicleExit @record,@user,0,NULL;
    IF NOT EXISTS (SELECT 1 FROM dbo.ParkingRecord WHERE record_id = @record AND exited_at IS NOT NULL
                   AND gross_fee = 0 AND amount_due = 0)
        OR (SELECT COUNT(*) FROM dbo.Payment) <> 1
        THROW 51220, N'短停放行结果或流水异常。', 1;

    -- 权益为左闭右开区间。验证月卡覆盖的停车仍保留原临停报价。
    SELECT @vehicle = vehicle_id FROM dbo.ParkingRecord WHERE record_id = @record;
    INSERT dbo.CardPackage(type_id, package_name, months, price, is_enabled)
        VALUES (@type,N'测试权益',1,1,1);
    SET @package = SCOPE_IDENTITY();
    INSERT dbo.MonthlyCard(vehicle_id) VALUES (@vehicle);
    SET @card = SCOPE_IDENTITY();
    DECLARE @from datetime2(0) = DATEADD(day,-1,@now), @until datetime2(0);
    SET @until = DATEADD(month,1,@from);
    INSERT dbo.CardTerm(card_id, package_id, term_kind, valid_from, valid_until, handled_by)
        VALUES (@card,@package,'ISSUE',@from,@until,@user);
    INSERT dbo.Payment(term_id, amount, channel, paid_at, collected_by)
        VALUES (SCOPE_IDENTITY(),1,'CASH',@from,@user);
    IF ISNULL(dbo.fn_IsMonthlyCardValid(@card,@from),0) <> 1
       OR ISNULL(dbo.fn_IsMonthlyCardValid(@card,@until),1) <> 0
       OR NOT EXISTS (SELECT 1 FROM dbo.v_ActiveMonthlyCard WHERE card_id = @card)
        THROW 51221, N'月卡生效或到期边界错误。', 1;
    EXEC dbo.usp_VehicleEntry N'豫A00001',@space,@user,NULL,@record OUTPUT;
    UPDATE dbo.ParkingRecord SET entered_at = DATEADD(minute,-30,@now) WHERE record_id = @record;
    -- 入场时卡有效，只对到期后的未覆盖时长计价。第二版首小时为 4 元。
    IF NOT EXISTS (SELECT 1 FROM dbo.fn_ParkingQuote(@record,DATEADD(second,1200,@until))
                   WHERE gross_fee > 0 AND amount_due = 0)
        OR NOT EXISTS (SELECT 1 FROM dbo.fn_ParkingQuote(@record,DATEADD(second,1201,@until))
                       WHERE amount_due = 4)
        THROW 51224, N'月卡到期后的 20 分钟免费界线有误。', 1;
    -- 模拟到期 10 分钟后续费。两次权益之间和第二次到期后的空档应合计后判免费。
    SAVE TRANSACTION FutureRenewal;
    DECLARE @renewed datetime2(0) = DATEADD(minute,10,@until);
    DECLARE @renewed_until datetime2(0) = DATEADD(month,1,@renewed);
    INSERT dbo.CardTerm(card_id, package_id, term_kind, valid_from, valid_until, handled_by)
        VALUES (@card,@package,'RENEW',@renewed,@renewed_until,@user);
    INSERT dbo.Payment(term_id, amount, channel, paid_at, collected_by)
        VALUES (SCOPE_IDENTITY(),1,'CASH',@renewed,@user);
    IF NOT EXISTS (SELECT 1 FROM dbo.fn_ParkingQuote(@record,DATEADD(second,600,@renewed_until))
                   WHERE amount_due = 0)
        OR NOT EXISTS (SELECT 1 FROM dbo.fn_ParkingQuote(@record,DATEADD(second,601,@renewed_until))
                       WHERE amount_due = 4)
        THROW 51225, N'分段月卡空档应合计后只判断一次免费门槛。', 1;
    ROLLBACK TRANSACTION FutureRenewal;
    EXEC dbo.usp_VehicleExit @record,@user,0,NULL;
    IF NOT EXISTS (SELECT 1 FROM dbo.ParkingRecord WHERE record_id = @record AND card_id = @card
                   AND exited_at IS NOT NULL AND gross_fee = 4 AND amount_due = 0)
       OR (SELECT COUNT(*) FROM dbo.Payment) <> 2
       OR NOT EXISTS (SELECT 1 FROM dbo.v_DailyRevenue WHERE revenue_date = CONVERT(date,@from)
                      AND parking_revenue = 0 AND card_revenue = 1 AND total_revenue = 1)
        THROW 51222, N'月卡结算未保留原价或重复收款。', 1;
    ROLLBACK TRANSACTION;
    PRINT N'临停计费、进出场、收款、月卡减免和视图用例通过，测试行已回滚。';
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;

-- 仅用于刚初始化的空测试库。所有数据均为合成测试夹具，回滚不恢复自增序号。
SET NOCOUNT ON;
SET ANSI_NULLS ON;
SET ANSI_PADDING ON;
SET ANSI_WARNINGS ON;
SET ARITHABORT ON;
SET CONCAT_NULL_YIELDS_NULL ON;
SET QUOTED_IDENTIFIER ON;
SET NUMERIC_ROUNDABORT OFF;

IF DB_ID() <= 4 OR @@TRANCOUNT <> 0 OR EXISTS (SELECT 1 FROM dbo.[Role])
    THROW 51100, N'需要刚初始化的独立测试库和新会话。', 1;

-- 允许在事务内捕捉预期的约束异常并继续下一项。
SET XACT_ABORT OFF;
BEGIN TRY
    BEGIN TRANSACTION;
    DECLARE @r int, @u int, @a int, @s int, @t int, @v int, @rule int, @p int,
            @now datetime2(0) = SYSDATETIME();
    INSERT dbo.[Role](role_code, role_name) VALUES ('TEST',N'测试角色');
    SET @r = SCOPE_IDENTITY();
    INSERT dbo.SysUser(role_id, username, password_hash, display_name, is_enabled)
        VALUES (@r,N'test-only','invalid-for-login',N'测试操作员',0);
    SET @u = SCOPE_IDENTITY();
    INSERT dbo.ParkingArea(area_code, area_name, is_enabled) VALUES (N'T',N'测试区',1);
    SET @a = SCOPE_IDENTITY();
    INSERT dbo.Space(area_id, code, space_type, service_state) VALUES (@a,N'T1',N'测试位','OPEN');
    SET @s = SCOPE_IDENTITY();
    INSERT dbo.VehicleType(type_name) VALUES (N'小型临时车');
    SET @t = SCOPE_IDENTITY();
    INSERT dbo.Vehicle(type_id, plate) VALUES (@t,N'测试甲');
    SET @v = SCOPE_IDENTITY();
    INSERT dbo.ChargingRule(type_id, effective_at, free_minutes, first_minutes, first_fee,
                            step_minutes, step_fee, cap_minutes, cap_fee, published_by)
        VALUES (@t,@now,20,60,5,60,1,1440,28,@u);
    SET @rule = SCOPE_IDENTITY();
    INSERT dbo.ParkingRecord(vehicle_id, space_id, rule_id, entered_at, entered_by)
        VALUES (@v,@s,@rule,@now,@u);
    SET @p = SCOPE_IDENTITY();

    BEGIN TRY
        UPDATE dbo.ParkingRecord SET exited_at = DATEADD(second,-1,@now),
            exited_by = @u, gross_fee = 0, amount_due = 0 WHERE record_id = @p;
        THROW 51101, N'未拒绝倒序时间', 1;
    END TRY
    BEGIN CATCH
        IF ERROR_NUMBER() <> 547 THROW;
    END CATCH;

    DECLARE @other int, @other_space int;
    INSERT dbo.Vehicle(type_id, plate) VALUES (@t,N'测试乙');
    SET @other = SCOPE_IDENTITY();
    INSERT dbo.Space(area_id, code, space_type, service_state) VALUES (@a,N'T2',N'测试位','OPEN');
    SET @other_space = SCOPE_IDENTITY();
    BEGIN TRY
        INSERT dbo.ParkingRecord(vehicle_id, space_id, rule_id, entered_at, entered_by)
            VALUES (@v,@other_space,@rule,@now,@u);
        THROW 51102, N'未拒绝同车重复入场', 1;
    END TRY
    BEGIN CATCH
        IF ERROR_NUMBER() NOT IN (2601,2627) THROW;
    END CATCH;
    BEGIN TRY
        INSERT dbo.ParkingRecord(vehicle_id, space_id, rule_id, entered_at, entered_by)
            VALUES (@other,@s,@rule,@now,@u);
        THROW 51103, N'未拒绝同位重复占用', 1;
    END TRY
    BEGIN CATCH
        IF ERROR_NUMBER() NOT IN (2601,2627) THROW;
    END CATCH;

    UPDATE dbo.ParkingRecord SET exited_at = DATEADD(hour,1,@now),
        exited_by = @u, gross_fee = 5, amount_due = 5 WHERE record_id = @p;
    INSERT dbo.Payment(record_id, amount, channel, paid_at, collected_by)
        VALUES (@p,5,'CASH',DATEADD(hour,1,@now),@u);
    BEGIN TRY
        INSERT dbo.Payment(record_id, amount, channel, paid_at, collected_by)
            VALUES (@p,5,'CASH',DATEADD(hour,1,@now),@u);
        THROW 51104, N'未拒绝重复收费', 1;
    END TRY
    BEGIN CATCH
        IF ERROR_NUMBER() NOT IN (2601,2627) THROW;
    END CATCH;
    BEGIN TRY
        INSERT dbo.Payment(amount, channel, paid_at, collected_by) VALUES (5,'CASH',@now,@u);
        THROW 51105, N'未拒绝无来源收款', 1;
    END TRY
    BEGIN CATCH
        IF ERROR_NUMBER() <> 547 THROW;
    END CATCH;
    INSERT dbo.ParkingRecord(vehicle_id, space_id, rule_id, entered_at, entered_by)
        VALUES (@v,@s,@rule,DATEADD(hour,2,@now),@u);
    UPDATE dbo.ParkingRecord SET exited_at = DATEADD(minute,140,@now),
        exited_by = @u, gross_fee = 0, amount_due = 0 WHERE vehicle_id = @v AND exited_at IS NULL;
    IF (SELECT COUNT(*) FROM dbo.Payment) <> 1 OR (SELECT COUNT(*) FROM dbo.ParkingRecord) <> 2
        THROW 51106, N'重复入场或免费结算结果不符', 1;
    DECLARE @card int, @package int, @term int;
    INSERT dbo.CardPackage(type_id, package_name, months, price, is_enabled)
        VALUES (@t,N'仅供约束测试',1,1,1);
    SET @package = SCOPE_IDENTITY();
    INSERT dbo.MonthlyCard(vehicle_id) VALUES (@other);
    SET @card = SCOPE_IDENTITY();
    BEGIN TRY
        UPDATE dbo.ParkingRecord SET card_id = @card WHERE record_id = @p;
        THROW 51107, N'未拒绝使用其他车辆的卡', 1;
    END TRY
    BEGIN CATCH
        IF ERROR_NUMBER() <> 547 THROW;
    END CATCH;
    INSERT dbo.CardTerm(card_id, package_id, term_kind, valid_from, valid_until, handled_by)
        VALUES (@card,@package,'ISSUE',@now,DATEADD(month,1,@now),@u);
    SET @term = SCOPE_IDENTITY();
    BEGIN TRY
        INSERT dbo.Payment(record_id, term_id, amount, channel, paid_at, collected_by)
            SELECT record_id,@term,1,'CASH',@now,@u FROM dbo.ParkingRecord WHERE amount_due = 0;
        THROW 51108, N'未拒绝双来源收款', 1;
    END TRY
    BEGIN CATCH
        IF ERROR_NUMBER() <> 547 THROW;
    END CATCH;
    INSERT dbo.Payment(term_id, amount, channel, paid_at, collected_by)
        VALUES (@term,1,'CASH',@now,@u);
    ROLLBACK TRANSACTION;
    PRINT N'约束用例通过，测试行已回滚。';
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;

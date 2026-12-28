-- 测试的学生、院系及经办账号均为合成数据。禁止在业务库执行。
SET NOCOUNT ON;
SET XACT_ABORT OFF;
IF DB_ID() <= 4 OR @@TRANCOUNT <> 0 OR EXISTS (SELECT 1 FROM dbo.[Role])
    THROW 51200, N'请选择专用空白测试库和独立会话。', 1;

BEGIN TRY
    BEGIN TRANSACTION;
    DECLARE @u int, @d int, @m int, @c int, @s int, @sem int, @early int,
            @today date = CONVERT(date,dbo.fn_LocalNow()), @tomorrow date, @yesterday date;
    SET @tomorrow = DATEADD(day,1,@today);
    SET @yesterday = DATEADD(day,-1,@today);
    INSERT dbo.[Role](role_code,role_name) VALUES ('REGISTRAR',N'测试学籍员');
    INSERT dbo.SysUser(role_id,username,password_hash,display_name,is_enabled)
    VALUES (SCOPE_IDENTITY(),N'clerk','invalid-for-login',N'经办人',1);
    SET @u = SCOPE_IDENTITY();
    INSERT dbo.Department(department_code,department_name) VALUES (N'T',N'测试院系');
    SET @d = SCOPE_IDENTITY();
    INSERT dbo.Major(department_id,major_code,major_name) VALUES (@d,N'J',N'测试专业');
    SET @m = SCOPE_IDENTITY();
    INSERT dbo.ClassGroup(major_id,class_code,class_name,entry_year) VALUES (@m,N'C',N'测试班',YEAR(@today));
    SET @c = SCOPE_IDENTITY();
    INSERT dbo.Semester(semester_name,start_date,end_date) VALUES (N'上期',@yesterday,@yesterday);
    SET @early = SCOPE_IDENTITY();
    INSERT dbo.Semester(semester_name,start_date,end_date) VALUES (N'本期',@today,@tomorrow);
    SET @sem = SCOPE_IDENTITY();

    BEGIN TRY
        EXEC dbo.usp_CreateStudent N'001',N'测试生','F',@tomorrow,@c,@u;
        THROW 51201, N'未来入学日应被拒绝。', 1;
    END TRY
    BEGIN CATCH
        IF ERROR_NUMBER() <> 51403 THROW;
    END CATCH;
    EXEC dbo.usp_CreateStudent N'001',N'测试生','F',@today,@c,@u;
    SELECT @s = student_id FROM dbo.v_StudentRoster
    WHERE student_no = N'001' AND department_id = @d AND major_id = @m
      AND class_id = @c AND status = 'ACTIVE' AND created_by = @u;
    IF @s IS NULL THROW 51202, N'花名册层级错误。', 1;
    BEGIN TRY
        EXEC dbo.usp_CreateStudent N'001',N'同号测试生','M',@today,@c,@u;
        THROW 51203, N'重复学号未拦截。', 1;
    END TRY
    BEGIN CATCH
        IF ERROR_NUMBER() <> 51402 THROW;
    END CATCH;
    BEGIN TRY
        EXEC dbo.usp_RegisterStudent @s,@early,@u;
        THROW 51204, N'入学前已结束的学期不得注册。', 1;
    END TRY
    BEGIN CATCH
        IF ERROR_NUMBER() <> 51403 THROW;
    END CATCH;
    EXEC dbo.usp_RegisterStudent @s,@sem,@u;
    BEGIN TRY
        EXEC dbo.usp_RegisterStudent @s,@sem,@u;
        THROW 51205, N'重复注册未拦截。', 1;
    END TRY
    BEGIN CATCH
        IF ERROR_NUMBER() <> 51405 THROW;
    END CATCH;
    IF (SELECT COUNT(*) FROM dbo.v_RegistrationHistory WHERE student_id = @s AND semester_id = @sem
        AND class_id = @c AND registered_by = @u) <> 1
       OR (SELECT COUNT(*) FROM dbo.OperationLog) <> 2 OR @@TRANCOUNT <> 1 OR XACT_STATE() <> 1
        THROW 51206, N'注册历史、审计日志或外层事务状态错误。', 1;
    ROLLBACK TRANSACTION;
    PRINT N'建档、注册、业务视图及异常回滚测试通过。';
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;

-- 在同一事务中依次验证异动条件、两人审核、注册快照与终态保护。
SET NOCOUNT ON;
SET XACT_ABORT OFF;
IF DB_ID() <= 4 OR @@TRANCOUNT <> 0 OR EXISTS (SELECT 1 FROM dbo.[Role])
    THROW 51500, N'请选择专用空白测试库和独立会话。', 1;

BEGIN TRY
    BEGIN TRANSACTION;
    DECLARE @admin int, @clerk int, @d int, @m int, @original int, @same int, @other int,
            @s int, @sem int, @q int, @today date = CONVERT(date,dbo.fn_LocalNow());
    INSERT dbo.[Role](role_code,role_name) VALUES ('ADMIN',N'测试管理员');
    INSERT dbo.SysUser(role_id,username,password_hash,display_name,is_enabled)
    VALUES (SCOPE_IDENTITY(),N'admin-test','invalid-for-login',N'审核人',1);
    SET @admin = SCOPE_IDENTITY();
    INSERT dbo.[Role](role_code,role_name) VALUES ('REGISTRAR',N'测试学籍员');
    INSERT dbo.SysUser(role_id,username,password_hash,display_name,is_enabled)
    VALUES (SCOPE_IDENTITY(),N'clerk-test','invalid-for-login',N'经办人',1);
    SET @clerk = SCOPE_IDENTITY();
    INSERT dbo.Department(department_code,department_name) VALUES (N'D',N'测试院系');
    SET @d = SCOPE_IDENTITY();
    INSERT dbo.Major(department_id,major_code,major_name) VALUES (@d,N'J1',N'第一专业');
    SET @m = SCOPE_IDENTITY();
    INSERT dbo.ClassGroup(major_id,class_code,class_name,entry_year) VALUES (@m,N'C1',N'原班',YEAR(@today));
    SET @original = SCOPE_IDENTITY();
    INSERT dbo.ClassGroup(major_id,class_code,class_name,entry_year) VALUES (@m,N'C2',N'同专业班',YEAR(@today));
    SET @same = SCOPE_IDENTITY();
    INSERT dbo.Major(department_id,major_code,major_name) VALUES (@d,N'J2',N'第二专业');
    INSERT dbo.ClassGroup(major_id,class_code,class_name,entry_year)
    VALUES (SCOPE_IDENTITY(),N'C3',N'目标专业班',YEAR(@today));
    SET @other = SCOPE_IDENTITY();
    INSERT dbo.Semester(semester_name,start_date,end_date) VALUES (N'学期',@today,@today);
    SET @sem = SCOPE_IDENTITY();
    EXEC dbo.usp_CreateStudent N'002',N'测试乙','M',@today,@original,@clerk;
    SELECT @s = student_id FROM dbo.Student WHERE student_no = N'002';
    EXEC dbo.usp_RegisterStudent @s,@sem,@clerk;

    EXEC dbo.usp_SubmitChange @s,'SUSPEND',NULL,N'测试自审',@admin;
    SELECT @q = request_id FROM dbo.ChangeRequest WHERE status = 'PENDING';
    BEGIN TRY
        EXEC dbo.usp_ReviewChange @q,'APPROVED',N'自审',@admin;
        THROW 51501, N'不应允许自审。', 1;
    END TRY
    BEGIN CATCH
        IF ERROR_NUMBER() <> 51400 THROW;
    END CATCH;
    BEGIN TRY
        EXEC dbo.usp_ReviewChange @q,'APPROVED',N'越权审核',@clerk;
        THROW 51502, N'不应允许学籍员审核。', 1;
    END TRY
    BEGIN CATCH
        IF ERROR_NUMBER() <> 51400 THROW;
    END CATCH;
    -- 仅测试事务模拟管理员提交后另一管理员审核。
    INSERT dbo.SysUser(role_id,username,password_hash,display_name,is_enabled)
    SELECT role_id,N'peer-admin','invalid-for-login',N'复核人',1 FROM dbo.[Role] WHERE role_code = 'ADMIN';
    DECLARE @peer int = SCOPE_IDENTITY();
    EXEC dbo.usp_ReviewChange @q,'REJECTED',N'驳回测试',@peer;
    IF NOT EXISTS (SELECT 1 FROM dbo.Student WHERE student_id = @s AND status = 'ACTIVE')
       OR NOT EXISTS (SELECT 1 FROM dbo.v_ChangeHistory WHERE request_id = @q AND status = 'REJECTED'
                      AND reviewed_by = @peer AND from_class_id = @original)
        THROW 51503, N'驳回结果有误。', 1;

    BEGIN TRY
        EXEC dbo.usp_SubmitChange @s,'TRANSFER_MAJOR',@same,N'同专业不得转专业',@clerk;
        THROW 51504, N'错误目标班未被拒绝。', 1;
    END TRY
    BEGIN CATCH
        IF ERROR_NUMBER() <> 51408 THROW;
    END CATCH;
    EXEC dbo.usp_SubmitChange @s,'TRANSFER_CLASS',@same,N'转班测试',@clerk;
    SELECT @q = request_id FROM dbo.ChangeRequest WHERE status = 'PENDING';
    BEGIN TRY
        EXEC dbo.usp_SubmitChange @s,'SUSPEND',NULL,N'重复申请',@clerk;
        THROW 51505, N'不应允许多笔待审。', 1;
    END TRY
    BEGIN CATCH
        IF ERROR_NUMBER() <> 51406 THROW;
    END CATCH;
    -- 保存点内模拟申请后已有其他修正，不能拿过时的原班记录覆盖现状。
    SAVE TRANSACTION StaleSource;
    UPDATE dbo.Student SET class_id = @other WHERE student_id = @s;
    BEGIN TRY
        EXEC dbo.usp_ReviewChange @q,'APPROVED',N'过期申请',@admin;
        THROW 51510, N'不应批准原班已变更的申请。', 1;
    END TRY
    BEGIN CATCH
        IF ERROR_NUMBER() <> 51411 THROW;
    END CATCH;
    IF NOT EXISTS (SELECT 1 FROM dbo.Student WHERE student_id = @s AND class_id = @other)
       OR NOT EXISTS (SELECT 1 FROM dbo.ChangeRequest WHERE request_id = @q AND status = 'PENDING')
        THROW 51511, N'拒绝过期申请后数据异常。', 1;
    ROLLBACK TRANSACTION StaleSource;
    EXEC dbo.usp_ReviewChange @q,'APPROVED',N'同意转班',@admin;
    BEGIN TRY
        EXEC dbo.usp_ReviewChange @q,'APPROVED',N'重复审核',@admin;
        THROW 51506, N'不应允许重复审核。', 1;
    END TRY
    BEGIN CATCH
        IF ERROR_NUMBER() <> 51410 THROW;
    END CATCH;
    EXEC dbo.usp_SubmitChange @s,'TRANSFER_MAJOR',@other,N'转专业测试',@clerk;
    SELECT @q = request_id FROM dbo.ChangeRequest WHERE status = 'PENDING';
    EXEC dbo.usp_ReviewChange @q,'APPROVED',N'同意转专业',@admin;
    IF NOT EXISTS (SELECT 1 FROM dbo.v_StudentRoster WHERE student_id = @s AND class_id = @other)
       OR NOT EXISTS (SELECT 1 FROM dbo.v_RegistrationHistory WHERE student_id = @s AND class_id = @original)
       OR NOT EXISTS (SELECT 1 FROM dbo.v_ChangeHistory WHERE request_id = @q
                      AND from_class_id = @same AND target_class_id = @other)
        THROW 51507, N'转专业或历史快照有误。', 1;

    EXEC dbo.usp_SubmitChange @s,'SUSPEND',NULL,N'休学测试',@clerk;
    SELECT @q = request_id FROM dbo.ChangeRequest WHERE status = 'PENDING';
    EXEC dbo.usp_ReviewChange @q,'APPROVED',N'同意休学',@admin;
    BEGIN TRY
        EXEC dbo.usp_RegisterStudent @s,@sem,@clerk;
        THROW 51508, N'休学状态不得注册。', 1;
    END TRY
    BEGIN CATCH
        IF ERROR_NUMBER() <> 51404 THROW;
    END CATCH;
    EXEC dbo.usp_SubmitChange @s,'RESUME',NULL,N'复学测试',@clerk;
    SELECT @q = request_id FROM dbo.ChangeRequest WHERE status = 'PENDING';
    EXEC dbo.usp_ReviewChange @q,'APPROVED',N'同意复学',@admin;
    EXEC dbo.usp_SubmitChange @s,'GRADUATE',NULL,N'毕业测试',@clerk;
    SELECT @q = request_id FROM dbo.ChangeRequest WHERE status = 'PENDING';
    EXEC dbo.usp_ReviewChange @q,'APPROVED',N'同意毕业',@admin;
    IF NOT EXISTS (SELECT 1 FROM dbo.Student WHERE student_id = @s AND status = 'GRADUATED')
       OR dbo.fn_NextStatus('GRADUATED','RESUME') IS NOT NULL
       OR ISNULL(dbo.fn_NextStatus('SUSPENDED','WITHDRAW'),'') <> 'WITHDRAWN'
       OR dbo.fn_NextStatus('WITHDRAWN','RESUME') IS NOT NULL
        THROW 51509, N'学籍终态有误。', 1;
    EXEC dbo.usp_CreateStudent N'003',N'测试丙','F',@today,@original,@clerk;
    SELECT @s = student_id FROM dbo.Student WHERE student_no = N'003';
    EXEC dbo.usp_SubmitChange @s,'WITHDRAW',NULL,N'退学测试',@clerk;
    SELECT @q = request_id FROM dbo.ChangeRequest WHERE status = 'PENDING';
    EXEC dbo.usp_ReviewChange @q,'APPROVED',N'同意退学',@admin;
    IF NOT EXISTS (SELECT 1 FROM dbo.Student WHERE student_id = @s AND status = 'WITHDRAWN')
        THROW 51512, N'退学未生效。', 1;
    ROLLBACK TRANSACTION;
    PRINT N'转班、转专业、休复学、退学、毕业和审批权限测试通过。';
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;

SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
GO

-- 建档成功时写入学生主表，学期注册另行办理。操作者编号只由已登录的后端提供。
CREATE OR ALTER PROCEDURE dbo.usp_CreateStudent
    @student_no nvarchar(32),
    @student_name nvarchar(64),
    @gender varchar(1),
    @admission_date date,
    @class_id int,
    @operator_id int
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @outer_tran int = @@TRANCOUNT, @student_id int, @now datetime2(0) = dbo.fn_LocalNow();
    IF @outer_tran = 0 SET XACT_ABORT ON;
    BEGIN TRY
        IF @outer_tran = 0 BEGIN TRANSACTION;
        ELSE SAVE TRANSACTION CreateStudent;

        IF NOT EXISTS (
            SELECT 1 FROM dbo.SysUser AS u WITH (HOLDLOCK)
            JOIN dbo.[Role] AS r WITH (HOLDLOCK) ON r.role_id = u.role_id
            WHERE u.user_id = @operator_id AND u.is_enabled = 1
              AND r.role_code IN ('ADMIN','REGISTRAR')
        ) THROW 51400, N'需要启用的管理员或学籍员账号。', 1;
        SET @student_no = TRIM(@student_no);
        SET @student_name = TRIM(@student_name);
        IF NULLIF(@student_no,N'') IS NULL OR NULLIF(@student_name,N'') IS NULL
           OR @gender IS NULL OR @gender NOT IN ('M','F')
           OR @admission_date IS NULL OR @admission_date > CONVERT(date,@now)
            THROW 51403, N'请核对学号、姓名、性别和入学日期。', 1;
        IF NOT EXISTS (SELECT 1 FROM dbo.ClassGroup WITH (HOLDLOCK) WHERE class_id = @class_id)
            THROW 51401, N'找不到班级。', 1;
        IF EXISTS (SELECT 1 FROM dbo.Student WITH (UPDLOCK,HOLDLOCK) WHERE student_no = @student_no)
            THROW 51402, N'该学号已建档。', 1;

        INSERT dbo.Student(student_no,student_name,gender,admission_date,class_id,status,created_at,created_by)
        VALUES (@student_no,@student_name,@gender,@admission_date,@class_id,'ACTIVE',@now,@operator_id);
        SET @student_id = SCOPE_IDENTITY();
        INSERT dbo.OperationLog(user_id,occurred_at,action_code,target_type,target_id,detail)
        VALUES (@operator_id,@now,'STUDENT_CREATE','Student',@student_id,N'新生建档');
        IF @outer_tran = 0 COMMIT TRANSACTION;
        SELECT @student_id AS student_id;
    END TRY
    BEGIN CATCH
        IF @outer_tran = 0 AND XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        ELSE IF @outer_tran > 0 AND XACT_STATE() = 1 ROLLBACK TRANSACTION CreateStudent;
        THROW;
    END CATCH;
END;
GO

CREATE OR ALTER PROCEDURE dbo.usp_RegisterStudent
    @student_id int,
    @semester_id int,
    @operator_id int
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @outer_tran int = @@TRANCOUNT, @registration_id int, @class_id int, @status varchar(16),
            @admission_date date, @end_date date, @now datetime2(0);
    IF @outer_tran = 0 SET XACT_ABORT ON;
    BEGIN TRY
        IF @outer_tran = 0 BEGIN TRANSACTION;
        ELSE SAVE TRANSACTION RegisterStudent;

        IF NOT EXISTS (
            SELECT 1 FROM dbo.SysUser AS u WITH (HOLDLOCK)
            JOIN dbo.[Role] AS r WITH (HOLDLOCK) ON r.role_id = u.role_id
            WHERE u.user_id = @operator_id AND u.is_enabled = 1
              AND r.role_code IN ('ADMIN','REGISTRAR')
        ) THROW 51400, N'需要启用的管理员或学籍员账号。', 1;
        -- 与异动审批先锁定同一学生，确保注册使用的是办理时的有效状态与班级。
        SELECT @class_id = class_id, @status = status, @admission_date = admission_date
        FROM dbo.Student WITH (UPDLOCK,HOLDLOCK) WHERE student_id = @student_id;
        SELECT @end_date = end_date FROM dbo.Semester WITH (HOLDLOCK) WHERE semester_id = @semester_id;
        IF @class_id IS NULL OR @end_date IS NULL THROW 51401, N'学生或学期不存在。', 1;
        IF @status <> 'ACTIVE' THROW 51404, N'仅在籍学生可以办理学期注册。', 1;
        IF @admission_date > @end_date THROW 51403, N'所选学期在入学前已结束。', 1;
        IF EXISTS (SELECT 1 FROM dbo.Registration WHERE student_id = @student_id AND semester_id = @semester_id)
            THROW 51405, N'该生本学期已注册。', 1;

        SET @now = dbo.fn_LocalNow();
        INSERT dbo.Registration(student_id,semester_id,class_id,registered_at,registered_by)
        VALUES (@student_id,@semester_id,@class_id,@now,@operator_id);
        SET @registration_id = SCOPE_IDENTITY();
        INSERT dbo.OperationLog(user_id,occurred_at,action_code,target_type,target_id,detail)
        VALUES (@operator_id,@now,'REGISTER','Registration',@registration_id,N'办理学期注册');
        IF @outer_tran = 0 COMMIT TRANSACTION;
        SELECT @registration_id AS registration_id;
    END TRY
    BEGIN CATCH
        IF @outer_tran = 0 AND XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        ELSE IF @outer_tran > 0 AND XACT_STATE() = 1 ROLLBACK TRANSACTION RegisterStudent;
        THROW;
    END CATCH;
END;
GO

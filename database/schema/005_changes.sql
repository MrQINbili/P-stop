SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
GO

CREATE OR ALTER PROCEDURE dbo.usp_SubmitChange
    @student_id int,
    @change_type varchar(20),
    @target_class_id int,
    @reason nvarchar(500),
    @operator_id int
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @outer_tran int = @@TRANCOUNT, @request_id int, @class_id int, @status varchar(16), @now datetime2(0);
    IF @outer_tran = 0 SET XACT_ABORT ON;
    BEGIN TRY
        IF @outer_tran = 0 BEGIN TRANSACTION;
        ELSE SAVE TRANSACTION SubmitChange;
        IF NOT EXISTS (
            SELECT 1 FROM dbo.SysUser AS u WITH (HOLDLOCK)
            JOIN dbo.[Role] AS r WITH (HOLDLOCK) ON r.role_id = u.role_id
            WHERE u.user_id = @operator_id AND u.is_enabled = 1
              AND r.role_code IN ('ADMIN','REGISTRAR')
        ) THROW 51400, N'需要启用的管理员或学籍员账号。', 1;
        SELECT @class_id = class_id, @status = status
        FROM dbo.Student WITH (UPDLOCK,HOLDLOCK) WHERE student_id = @student_id;
        IF @class_id IS NULL THROW 51401, N'学生不存在。', 1;
        IF EXISTS (SELECT 1 FROM dbo.ChangeRequest WHERE student_id = @student_id AND status = 'PENDING')
            THROW 51406, N'请先处理已有的待审申请。', 1;
        IF dbo.fn_NextStatus(@status,@change_type) IS NULL
            THROW 51407, N'当前学籍状态不允许该异动。', 1;
        IF NULLIF(TRIM(@reason),N'') IS NULL THROW 51409, N'请填写申请原因。', 1;
        IF @change_type IN ('TRANSFER_MAJOR','TRANSFER_CLASS')
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM dbo.ClassGroup AS src WITH (HOLDLOCK)
                JOIN dbo.ClassGroup AS dest WITH (HOLDLOCK) ON dest.entry_year = src.entry_year
                WHERE src.class_id = @class_id AND dest.class_id = @target_class_id
                  AND src.class_id <> dest.class_id
                  AND ((@change_type = 'TRANSFER_MAJOR' AND src.major_id <> dest.major_id)
                    OR (@change_type = 'TRANSFER_CLASS' AND src.major_id = dest.major_id))
            ) THROW 51408, N'请核对原班、目标班的年级及专业。', 1;
        END
        ELSE IF @target_class_id IS NOT NULL THROW 51408, N'此项异动不需要目标班级。', 1;

        SET @now = dbo.fn_LocalNow();
        INSERT dbo.ChangeRequest(student_id,change_type,from_class_id,target_class_id,from_status,
                                 reason,status,submitted_at,submitted_by)
        VALUES (@student_id,@change_type,@class_id,@target_class_id,@status,TRIM(@reason),'PENDING',@now,@operator_id);
        SET @request_id = SCOPE_IDENTITY();
        INSERT dbo.OperationLog(user_id,occurred_at,action_code,target_type,target_id,detail)
        VALUES (@operator_id,@now,'CHANGE_SUBMIT','ChangeRequest',@request_id,N'提交学籍异动申请');
        IF @outer_tran = 0 COMMIT TRANSACTION;
        SELECT @request_id AS request_id;
    END TRY
    BEGIN CATCH
        IF @outer_tran = 0 AND XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        ELSE IF @outer_tran > 0 AND XACT_STATE() = 1 ROLLBACK TRANSACTION SubmitChange;
        THROW;
    END CATCH;
END;
GO

CREATE OR ALTER PROCEDURE dbo.usp_ReviewChange
    @request_id int,
    @decision varchar(16),
    @review_note nvarchar(500),
    @operator_id int
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @outer_tran int = @@TRANCOUNT, @student_id int, @current_class int, @current_status varchar(16),
            @from_class int, @from_status varchar(16), @change_type varchar(20), @target_class int,
            @state varchar(16), @new_status varchar(16), @author int, @now datetime2(0);
    IF @outer_tran = 0 SET XACT_ABORT ON;
    BEGIN TRY
        IF @outer_tran = 0 BEGIN TRANSACTION;
        ELSE SAVE TRANSACTION ReviewChange;
        IF NOT EXISTS (
            SELECT 1 FROM dbo.SysUser AS u WITH (HOLDLOCK)
            JOIN dbo.[Role] AS r WITH (HOLDLOCK) ON r.role_id = u.role_id
            WHERE u.user_id = @operator_id AND u.is_enabled = 1 AND r.role_code = 'ADMIN'
        ) THROW 51400, N'需要管理员审核。', 1;
        IF @decision IS NULL OR @decision NOT IN ('APPROVED','REJECTED') OR NULLIF(TRIM(@review_note),N'') IS NULL
            THROW 51409, N'请核对处理结果并填写审核意见。', 1;

        -- 与申请和注册遵循相同锁序，再读一次申请，避免两个审核人同时改档。
        SELECT @student_id = student_id FROM dbo.ChangeRequest WHERE request_id = @request_id;
        SELECT @current_class = class_id, @current_status = status
        FROM dbo.Student WITH (UPDLOCK,HOLDLOCK) WHERE student_id = @student_id;
        SELECT @state = status, @author = submitted_by, @change_type = change_type,
               @from_class = from_class_id, @from_status = from_status, @target_class = target_class_id
        FROM dbo.ChangeRequest WITH (UPDLOCK,HOLDLOCK)
        WHERE request_id = @request_id AND student_id = @student_id;
        IF @state IS NULL THROW 51401, N'找不到异动申请。', 1;
        IF @state <> 'PENDING' THROW 51410, N'此申请已经处理。', 1;
        IF @author = @operator_id THROW 51400, N'申请人不能审核本人的申请。', 1;

        SET @now = dbo.fn_LocalNow();
        IF @decision = 'APPROVED'
        BEGIN
            SET @new_status = dbo.fn_NextStatus(@current_status,@change_type);
            IF @current_class <> @from_class OR @current_status <> @from_status OR @new_status IS NULL
                THROW 51411, N'原学籍已变更，不能按旧申请批准。', 1;
            UPDATE dbo.Student
            SET class_id = COALESCE(@target_class,class_id), status = @new_status
            WHERE student_id = @student_id;
        END;
        UPDATE dbo.ChangeRequest
        SET status = @decision, reviewed_at = @now, reviewed_by = @operator_id, review_note = TRIM(@review_note)
        WHERE request_id = @request_id;
        INSERT dbo.OperationLog(user_id,occurred_at,action_code,target_type,target_id,detail)
        VALUES (@operator_id,@now,CASE WHEN @decision = 'APPROVED' THEN 'CHANGE_APPROVE' ELSE 'CHANGE_REJECT' END,
                'ChangeRequest',@request_id,N'审核学籍异动申请');
        IF @outer_tran = 0 COMMIT TRANSACTION;
        SELECT @request_id AS request_id, @decision AS status;
    END TRY
    BEGIN CATCH
        IF @outer_tran = 0 AND XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        ELSE IF @outer_tran > 0 AND XACT_STATE() = 1 ROLLBACK TRANSACTION ReviewChange;
        THROW;
    END CATCH;
END;
GO

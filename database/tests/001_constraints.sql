-- 仅在新建的空白测试库执行。预期约束异常只回退失败语句，末尾回滚全部样本。
SET NOCOUNT ON;
SET XACT_ABORT OFF;
IF DB_ID() <= 4 OR @@TRANCOUNT <> 0 OR EXISTS (SELECT 1 FROM dbo.[Role])
    THROW 51100, N'请选择专用空白测试库和独立会话。', 1;

BEGIN TRY
    BEGIN TRANSACTION;
    DECLARE @today date = CONVERT(date,dbo.fn_LocalNow());
    BEGIN TRY
        INSERT dbo.Semester(semester_name,start_date,end_date)
        VALUES (N'倒序学期',@today,DATEADD(day,-1,@today));
        THROW 51101, N'学期日期约束失效。', 1;
    END TRY
    BEGIN CATCH
        IF ERROR_NUMBER() <> 547 THROW;
    END CATCH;
    BEGIN TRY
        INSERT dbo.Major(department_id,major_code,major_name) VALUES (-1,N'T',N'无院系专业');
        THROW 51102, N'院系外键失效。', 1;
    END TRY
    BEGIN CATCH
        IF ERROR_NUMBER() <> 547 THROW;
    END CATCH;
    INSERT dbo.Department(department_code,department_name) VALUES (N'T',N'测试院系');
    BEGIN TRY
        INSERT dbo.Department(department_code,department_name) VALUES (N'T',N'另一院系');
        THROW 51103, N'院系代码唯一性失效。', 1;
    END TRY
    BEGIN CATCH
        IF ERROR_NUMBER() NOT IN (2601,2627) THROW;
    END CATCH;
    IF (SELECT COUNT(*) FROM dbo.Department) <> 1 OR EXISTS (SELECT 1 FROM dbo.Semester)
       OR EXISTS (SELECT 1 FROM dbo.Major) THROW 51104, N'拒绝写入后数据异常。', 1;
    ROLLBACK TRANSACTION;
    PRINT N'院系唯一性、专业外键和学期日期测试通过。';
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;

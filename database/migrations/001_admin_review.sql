-- 在启动器完成结构校验后的事务内执行。只更新旧版的审核约束。
DECLARE @old_constraint sysname;
SELECT @old_constraint = name
FROM sys.check_constraints
WHERE parent_object_id = OBJECT_ID(N'dbo.ChangeRequest')
  AND REPLACE(REPLACE(REPLACE(definition,N'[',N''),N']',N''),N' ',N'')
      LIKE N'%reviewed_by<>submitted_by%';

IF @old_constraint IS NOT NULL
BEGIN
    DECLARE @ddl nvarchar(max) = N'ALTER TABLE dbo.ChangeRequest DROP CONSTRAINT '
        + QUOTENAME(@old_constraint);
    EXEC sys.sp_executesql @ddl;
    ALTER TABLE dbo.ChangeRequest WITH CHECK ADD CONSTRAINT CK_ChangeRequest_Review
        CHECK ((status = 'PENDING' AND reviewed_at IS NULL AND reviewed_by IS NULL AND review_note IS NULL)
            OR (status IN ('APPROVED','REJECTED') AND reviewed_at IS NOT NULL
                AND reviewed_at >= submitted_at AND reviewed_by IS NOT NULL
                AND review_note IS NOT NULL AND LEN(TRIM(review_note)) > 0));
END;
SELECT CONVERT(bit, CASE WHEN @old_constraint IS NULL THEN 0 ELSE 1 END) AS upgraded;

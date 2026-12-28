:on error exit
-- 从 database 目录使用 sqlcmd 执行。首个批次先拒绝非空库和不适用的实例。
SET NOCOUNT ON;
IF DB_ID() <= 4 OR @@TRANCOUNT <> 0
   OR CONVERT(int, SERVERPROPERTY('ProductMajorVersion')) <> 17
   OR EXISTS (SELECT 1 FROM sys.objects WHERE is_ms_shipped = 0)
    THROW 51600, N'仅允许 SQL Server 2025 上独立新建的空白测试库。', 1;
SELECT DB_NAME() AS test_database, SERVERPROPERTY('ProductVersion') AS engine_version;
GO
:r schema/001_students.sql
GO
:r schema/002_functions.sql
:r schema/003_views.sql
:r schema/004_students.sql
:r schema/005_changes.sql

IF (SELECT COUNT(*) FROM sys.tables WHERE is_ms_shipped = 0) <> 10
   OR (SELECT COUNT(*) FROM sys.foreign_keys WHERE is_ms_shipped = 0) <> 15
   OR (SELECT COUNT(*) FROM sys.views WHERE is_ms_shipped = 0) <> 3
   OR (SELECT COUNT(*) FROM sys.objects WHERE is_ms_shipped = 0 AND type IN ('FN','IF')) <> 2
   OR (SELECT COUNT(*) FROM sys.procedures WHERE is_ms_shipped = 0) <> 4
    THROW 51601, N'对象数量与交付清单不符。', 1;
GO
:r tests/001_constraints.sql
GO
:r tests/002_workflow.sql
GO
:r tests/005_changes.sql
GO
IF @@TRANCOUNT <> 0 OR EXISTS (SELECT 1 FROM dbo.[Role])
   OR EXISTS (SELECT 1 FROM dbo.Student) OR EXISTS (SELECT 1 FROM dbo.ChangeRequest)
    THROW 51602, N'检测到测试事务或业务行残留。', 1;
PRINT N'PASS - 学籍数据库对象、约束、建档、注册与异动测试均通过。';
GO

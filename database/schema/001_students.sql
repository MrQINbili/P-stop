-- SQL Server 2025。仅在新建的空白实训库中，以独立会话执行整个批次。
SET NOCOUNT ON;
SET XACT_ABORT ON;
SET ANSI_NULLS ON;
SET ANSI_PADDING ON;
SET ANSI_WARNINGS ON;
SET ARITHABORT ON;
SET CONCAT_NULL_YIELDS_NULL ON;
SET QUOTED_IDENTIFIER ON;
SET NUMERIC_ROUNDABORT OFF;

IF DB_ID() <= 4 OR @@TRANCOUNT <> 0 OR EXISTS (SELECT 1 FROM sys.tables WHERE is_ms_shipped = 0)
    THROW 51000, N'请选择无用户表的独立实训库，并结束已有事务。', 1;

BEGIN TRY
BEGIN TRANSACTION;

CREATE TABLE dbo.[Role] ( -- 角色
    role_id int IDENTITY(1,1) NOT NULL PRIMARY KEY, -- 角色主键
    role_code varchar(32) NOT NULL UNIQUE, -- 稳定权限代码
    role_name nvarchar(32) NOT NULL UNIQUE, -- 显示名称
    CHECK (LEN(TRIM(role_code)) > 0 AND LEN(TRIM(role_name)) > 0)
);

CREATE TABLE dbo.[SysUser] ( -- 系统用户
    user_id int IDENTITY(1,1) NOT NULL PRIMARY KEY, -- 用户主键
    role_id int NOT NULL REFERENCES dbo.[Role](role_id), -- 当前角色
    username nvarchar(64) NOT NULL UNIQUE, -- 登录名
    password_hash varchar(255) NOT NULL, -- 密码验证摘要，禁止明文
    display_name nvarchar(64) NOT NULL, -- 经办人显示名
    is_enabled bit NOT NULL, -- 是否允许登录
    CHECK (LEN(TRIM(username)) > 0 AND LEN(TRIM(display_name)) > 0 AND LEN(TRIM(password_hash)) > 0)
);

CREATE TABLE dbo.[Department] ( -- 院系
    department_id int IDENTITY(1,1) NOT NULL PRIMARY KEY, -- 院系主键
    department_code nvarchar(32) NOT NULL UNIQUE, -- 院系代码，全校唯一
    department_name nvarchar(64) NOT NULL UNIQUE, -- 院系名称
    CHECK (LEN(TRIM(department_code)) > 0 AND LEN(TRIM(department_name)) > 0)
);

CREATE TABLE dbo.[Major] ( -- 专业
    major_id int IDENTITY(1,1) NOT NULL PRIMARY KEY, -- 专业主键
    department_id int NOT NULL REFERENCES dbo.[Department](department_id), -- 所属院系
    major_code nvarchar(32) NOT NULL UNIQUE, -- 校内专业代码
    major_name nvarchar(64) NOT NULL, -- 院系内唯一的专业名称
    UNIQUE (department_id, major_name),
    CHECK (LEN(TRIM(major_code)) > 0 AND LEN(TRIM(major_name)) > 0)
);

CREATE TABLE dbo.[ClassGroup] ( -- 行政班
    class_id int IDENTITY(1,1) NOT NULL PRIMARY KEY, -- 班级主键
    major_id int NOT NULL REFERENCES dbo.[Major](major_id), -- 所属专业
    class_code nvarchar(32) NOT NULL UNIQUE, -- 班级代码，全校唯一
    class_name nvarchar(64) NOT NULL, -- 同一专业、同一年级内唯一
    entry_year smallint NOT NULL, -- 入学年份，即年级
    UNIQUE (major_id, entry_year, class_name),
    CHECK (LEN(TRIM(class_code)) > 0 AND LEN(TRIM(class_name)) > 0 AND entry_year BETWEEN 1000 AND 9999)
);

CREATE TABLE dbo.[Semester] ( -- 学期
    semester_id int IDENTITY(1,1) NOT NULL PRIMARY KEY, -- 学期主键
    semester_name nvarchar(64) NOT NULL UNIQUE, -- 校内学期名称
    start_date date NOT NULL, -- 起始日，含
    end_date date NOT NULL, -- 结束日，含
    CHECK (LEN(TRIM(semester_name)) > 0 AND start_date <= end_date)
);

CREATE TABLE dbo.[Student] ( -- 学生
    student_id int IDENTITY(1,1) NOT NULL PRIMARY KEY, -- 学生主键
    student_no nvarchar(32) NOT NULL UNIQUE, -- 校内学号，保留前导零
    student_name nvarchar(64) NOT NULL, -- 姓名，允许重名
    gender varchar(1) NOT NULL, -- M 男，F 女
    admission_date date NOT NULL, -- 入学日期
    class_id int NOT NULL REFERENCES dbo.[ClassGroup](class_id), -- 当前或离校时所在班级
    status varchar(16) NOT NULL, -- 在籍、休学、退学或毕业
    created_at datetime2(0) NOT NULL, -- 建档时间
    created_by int NOT NULL REFERENCES dbo.[SysUser](user_id), -- 建档人
    CHECK (LEN(TRIM(student_no)) > 0 AND LEN(TRIM(student_name)) > 0),
    CHECK (gender IN ('M','F') AND admission_date <= CONVERT(date,created_at)),
    CHECK (status IN ('ACTIVE','SUSPENDED','WITHDRAWN','GRADUATED'))
);
CREATE INDEX IX_Student_Class ON dbo.[Student](class_id, status);

CREATE TABLE dbo.[Registration] ( -- 学期注册
    registration_id int IDENTITY(1,1) NOT NULL PRIMARY KEY, -- 注册记录主键
    student_id int NOT NULL REFERENCES dbo.[Student](student_id), -- 注册学生
    semester_id int NOT NULL REFERENCES dbo.[Semester](semester_id), -- 注册学期
    class_id int NOT NULL REFERENCES dbo.[ClassGroup](class_id), -- 办理当时的班级，异动后保留
    registered_at datetime2(0) NOT NULL, -- 办理时刻
    registered_by int NOT NULL REFERENCES dbo.[SysUser](user_id), -- 注册经办人
    UNIQUE (student_id, semester_id)
);
CREATE INDEX IX_Registration_Semester ON dbo.[Registration](semester_id, class_id);

CREATE TABLE dbo.[ChangeRequest] ( -- 学籍异动
    request_id int IDENTITY(1,1) NOT NULL PRIMARY KEY, -- 申请主键
    student_id int NOT NULL REFERENCES dbo.[Student](student_id), -- 申请涉及的学生
    change_type varchar(20) NOT NULL, -- 转专业、转班、休学、复学、退学或毕业
    from_class_id int NOT NULL REFERENCES dbo.[ClassGroup](class_id), -- 申请时的原班级
    target_class_id int NULL REFERENCES dbo.[ClassGroup](class_id), -- 转专业和转班必须指定的目标班
    from_status varchar(16) NOT NULL, -- 申请时的学籍状态
    reason nvarchar(500) NOT NULL, -- 申请原因，不录入敏感证明原文
    status varchar(16) NOT NULL, -- 待审、通过或驳回
    submitted_at datetime2(0) NOT NULL, -- 提交时刻
    submitted_by int NOT NULL REFERENCES dbo.[SysUser](user_id), -- 提交人
    reviewed_at datetime2(0) NULL, -- 审核时刻
    reviewed_by int NULL REFERENCES dbo.[SysUser](user_id), -- 审核人，不得为提交人
    review_note nvarchar(500) NULL, -- 审核意见，处理后必填
    CHECK (LEN(TRIM(reason)) > 0),
    CHECK ((from_status = 'ACTIVE' AND change_type IN ('TRANSFER_MAJOR','TRANSFER_CLASS','SUSPEND','WITHDRAW','GRADUATE'))
        OR (from_status = 'SUSPENDED' AND change_type IN ('RESUME','WITHDRAW'))),
    CHECK ((change_type IN ('TRANSFER_MAJOR','TRANSFER_CLASS') AND target_class_id IS NOT NULL AND from_class_id <> target_class_id)
        OR (change_type NOT IN ('TRANSFER_MAJOR','TRANSFER_CLASS') AND target_class_id IS NULL)),
    CHECK ((status = 'PENDING' AND reviewed_at IS NULL AND reviewed_by IS NULL AND review_note IS NULL)
        OR (status IN ('APPROVED','REJECTED') AND reviewed_at IS NOT NULL AND reviewed_at >= submitted_at
            AND reviewed_by IS NOT NULL AND reviewed_by <> submitted_by
            AND review_note IS NOT NULL AND LEN(TRIM(review_note)) > 0))
);
CREATE UNIQUE INDEX UX_Change_Pending ON dbo.[ChangeRequest](student_id) WHERE status = 'PENDING';
CREATE INDEX IX_Change_History ON dbo.[ChangeRequest](student_id, request_id DESC);

CREATE TABLE dbo.[OperationLog] ( -- 操作审计
    log_id bigint IDENTITY(1,1) NOT NULL PRIMARY KEY, -- 日志主键
    user_id int NOT NULL REFERENCES dbo.[SysUser](user_id), -- 操作人
    occurred_at datetime2(0) NOT NULL, -- 操作时刻
    action_code varchar(64) NOT NULL, -- 事件代码
    target_type varchar(64) NOT NULL, -- 操作对象类别
    target_id bigint NOT NULL, -- 对象标识，仅作审计快照
    detail nvarchar(1000) NOT NULL, -- 脱敏后的变更摘要或异常原因
    CHECK (LEN(TRIM(action_code)) > 0 AND LEN(TRIM(target_type)) > 0 AND LEN(TRIM(detail)) > 0)
);

COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;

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

CREATE TABLE dbo.[SysUser] ( -- 操作员
    user_id int IDENTITY(1,1) NOT NULL PRIMARY KEY, -- 用户主键
    role_id int NOT NULL REFERENCES dbo.[Role](role_id), -- 当前角色
    username nvarchar(64) NOT NULL UNIQUE, -- 登录名
    password_hash varchar(255) NOT NULL, -- 密码验证摘要，禁止明文
    display_name nvarchar(64) NOT NULL, -- 经办人显示名
    is_enabled bit NOT NULL, -- 是否允许登录
    CHECK (LEN(TRIM(username)) > 0 AND LEN(TRIM(display_name)) > 0 AND LEN(TRIM(password_hash)) > 0)
);

CREATE TABLE dbo.[ParkingArea] ( -- 停车区域
    area_id int IDENTITY(1,1) NOT NULL PRIMARY KEY, -- 区域主键
    area_code nvarchar(32) NOT NULL UNIQUE, -- 场内区域编号
    area_name nvarchar(64) NOT NULL, -- 区域名称
    floor_label nvarchar(32) NULL, -- 楼层标识
    is_enabled bit NOT NULL, -- 是否开放分配
    CHECK (LEN(TRIM(area_code)) > 0 AND LEN(TRIM(area_name)) > 0)
);

CREATE TABLE dbo.[Space] ( -- 车位
    space_id int IDENTITY(1,1) NOT NULL PRIMARY KEY, -- 车位主键
    area_id int NOT NULL REFERENCES dbo.[ParkingArea](area_id), -- 所属区域
    code nvarchar(32) NOT NULL, -- 区域内编号
    space_type nvarchar(32) NOT NULL, -- 车位类别
    service_state varchar(12) NOT NULL, -- OPEN 开放、REPAIR 维修、DISABLED 停用
    UNIQUE (area_id, code),
    CHECK (LEN(TRIM(code)) > 0 AND LEN(TRIM(space_type)) > 0),
    CHECK (service_state IN ('OPEN','REPAIR','DISABLED'))
);

CREATE TABLE dbo.[VehicleType] ( -- 计费车型
    type_id int IDENTITY(1,1) NOT NULL PRIMARY KEY, -- 车型主键
    type_name nvarchar(32) NOT NULL UNIQUE, -- 互斥的计费分类
    CHECK (LEN(TRIM(type_name)) > 0)
);

CREATE TABLE dbo.[Vehicle] ( -- 车辆
    vehicle_id int IDENTITY(1,1) NOT NULL PRIMARY KEY, -- 车辆主键
    type_id int NOT NULL REFERENCES dbo.[VehicleType](type_id), -- 计费车型
    plate nvarchar(20) NOT NULL UNIQUE, -- 规范化后的车牌
    CHECK (LEN(TRIM(plate)) > 0)
);

CREATE TABLE dbo.[ChargingRule] ( -- 临停费率版本
    rule_id int IDENTITY(1,1) NOT NULL PRIMARY KEY, -- 费率版本主键
    type_id int NOT NULL REFERENCES dbo.[VehicleType](type_id), -- 适用车型
    effective_at datetime2(0) NOT NULL, -- 生效时刻，下一版生效时本版终止
    free_minutes int NOT NULL, -- 入场免费门槛，含上限
    first_minutes int NOT NULL, -- 首段长度，含免费门槛
    first_fee decimal(12,2) NOT NULL, -- 首段价格，元
    step_minutes int NOT NULL, -- 续费单位长度
    step_fee decimal(12,2) NOT NULL, -- 每个续费单位价格，元
    cap_minutes int NOT NULL, -- 连续封顶周期长度
    cap_fee decimal(12,2) NOT NULL, -- 每周期最高金额，元
    published_by int NOT NULL REFERENCES dbo.[SysUser](user_id), -- 发布人
    UNIQUE (type_id, effective_at),
    CHECK (free_minutes >= 0 AND free_minutes < first_minutes AND first_minutes <= cap_minutes),
    CHECK (step_minutes > 0 AND step_minutes <= cap_minutes),
    CHECK (first_fee >= 0 AND step_fee >= 0 AND cap_fee >= first_fee)
);

CREATE TABLE dbo.[CardPackage] ( -- 月卡套餐版本
    package_id int IDENTITY(1,1) NOT NULL PRIMARY KEY, -- 套餐版本主键
    type_id int NOT NULL REFERENCES dbo.[VehicleType](type_id), -- 适用车型
    package_name nvarchar(64) NOT NULL, -- 套餐名称
    months int NOT NULL, -- 自然月数
    price decimal(12,2) NOT NULL, -- 套餐原价，元
    is_enabled bit NOT NULL, -- 是否允许新购与续费
    CHECK (LEN(TRIM(package_name)) > 0 AND months > 0 AND price > 0)
);

CREATE TABLE dbo.[MonthlyCard] ( -- 车辆月卡
    card_id int IDENTITY(1,1) NOT NULL PRIMARY KEY, -- 月卡主键
    vehicle_id int NOT NULL REFERENCES dbo.[Vehicle](vehicle_id), -- 绑定车辆
    disabled_at datetime2(0) NULL, -- 停用时刻，空表示未停用
    disabled_by int NULL REFERENCES dbo.[SysUser](user_id), -- 停用人
    CHECK ((disabled_at IS NULL AND disabled_by IS NULL) OR (disabled_at IS NOT NULL AND disabled_by IS NOT NULL)),
    UNIQUE (vehicle_id, card_id)
);
CREATE UNIQUE INDEX UX_Card_Open ON dbo.[MonthlyCard](vehicle_id) WHERE disabled_at IS NULL;

CREATE TABLE dbo.[CardTerm] ( -- 开卡与续费权益
    term_id int IDENTITY(1,1) NOT NULL PRIMARY KEY, -- 一次办理主键
    card_id int NOT NULL REFERENCES dbo.[MonthlyCard](card_id), -- 所属月卡
    package_id int NOT NULL REFERENCES dbo.[CardPackage](package_id), -- 购买时套餐版本
    term_kind varchar(8) NOT NULL, -- ISSUE 新办、RENEW 续费
    valid_from datetime2(0) NOT NULL, -- 权益开始，含
    valid_until datetime2(0) NOT NULL, -- 权益结束，不含
    handled_by int NOT NULL REFERENCES dbo.[SysUser](user_id), -- 办理人
    UNIQUE (card_id, valid_from),
    CHECK (term_kind IN ('ISSUE','RENEW') AND valid_until > valid_from)
);
CREATE UNIQUE INDEX UX_Term_Issue ON dbo.[CardTerm](card_id) WHERE term_kind = 'ISSUE';

CREATE TABLE dbo.[ParkingRecord] ( -- 停车与出场结算
    record_id int IDENTITY(1,1) NOT NULL PRIMARY KEY, -- 一次停车主键
    vehicle_id int NOT NULL REFERENCES dbo.[Vehicle](vehicle_id), -- 停放车辆
    space_id int NOT NULL REFERENCES dbo.[Space](space_id), -- 分配车位
    rule_id int NOT NULL REFERENCES dbo.[ChargingRule](rule_id), -- 锁定的入场费率版本
    card_id int NULL, -- 适用月卡，与车辆组成复合外键
    entered_at datetime2(0) NOT NULL, -- 入场时间
    entered_by int NOT NULL REFERENCES dbo.[SysUser](user_id), -- 入场操作员
    exited_at datetime2(0) NULL, -- 出场时间，空表示在场
    exited_by int NULL REFERENCES dbo.[SysUser](user_id), -- 出场操作员
    gross_fee decimal(12,2) NULL, -- 未使用月卡时的临停原价，元
    amount_due decimal(12,2) NULL, -- 结算应收，元
    FOREIGN KEY (vehicle_id, card_id) REFERENCES dbo.[MonthlyCard](vehicle_id, card_id),
    CHECK ((exited_at IS NULL AND exited_by IS NULL AND gross_fee IS NULL AND amount_due IS NULL)
        OR (exited_at IS NOT NULL AND exited_at >= entered_at AND exited_by IS NOT NULL
            AND gross_fee IS NOT NULL AND amount_due IS NOT NULL AND amount_due BETWEEN 0 AND gross_fee
            AND (card_id IS NOT NULL OR amount_due = gross_fee)))
);
CREATE UNIQUE INDEX UX_Parking_Vehicle ON dbo.[ParkingRecord](vehicle_id) WHERE exited_at IS NULL;
CREATE UNIQUE INDEX UX_Parking_Space ON dbo.[ParkingRecord](space_id) WHERE exited_at IS NULL;
CREATE INDEX IX_Parking_History ON dbo.[ParkingRecord](vehicle_id, entered_at DESC);

CREATE TABLE dbo.[Payment] ( -- 成功收款流水
    payment_id int IDENTITY(1,1) NOT NULL PRIMARY KEY, -- 流水号
    record_id int NULL REFERENCES dbo.[ParkingRecord](record_id), -- 临停来源，与权益二选一
    term_id int NULL REFERENCES dbo.[CardTerm](term_id), -- 开卡或续费来源
    amount decimal(12,2) NOT NULL, -- 实收金额，元
    channel varchar(16) NOT NULL, -- CASH 现金、WECHAT 微信、ALIPAY 支付宝
    paid_at datetime2(0) NOT NULL, -- 实际收款时间
    collected_by int NOT NULL REFERENCES dbo.[SysUser](user_id), -- 收款人
    CHECK ((record_id IS NULL AND term_id IS NOT NULL) OR (record_id IS NOT NULL AND term_id IS NULL)),
    CHECK (amount > 0 AND channel IN ('CASH','WECHAT','ALIPAY'))
);
CREATE UNIQUE INDEX UX_Payment_Parking ON dbo.[Payment](record_id) WHERE record_id IS NOT NULL;
CREATE UNIQUE INDEX UX_Payment_Term ON dbo.[Payment](term_id) WHERE term_id IS NOT NULL;
CREATE INDEX IX_Payment_Time ON dbo.[Payment](paid_at) INCLUDE (amount, collected_by);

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

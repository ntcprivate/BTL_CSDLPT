-- ============================================================
-- DISTRIBUTED BANKING SYSTEM - HUB DATABASE INIT SCRIPT
-- Purpose: Hub database with metadata + FEDERATED tables
-- Author: Solution Architect
-- Date: 2026
-- ============================================================
SET NAMES 'utf8mb4';
SET CHARACTER SET utf8mb4;
USE mysql;

-- ============================================================
-- 1. CREATE HUB DATABASE
-- ============================================================
DROP DATABASE IF EXISTS hub_db;
CREATE DATABASE hub_db 
  CHARACTER SET utf8mb4 
  COLLATE utf8mb4_unicode_ci;

USE hub_db;

-- ============================================================
-- 2. METADATA TABLES (Local Tables - Not Federated)
-- ============================================================

-- 2.1 Shard Mapping Table
-- Lưu mapping giữa shard và spoke
CREATE TABLE shard_mapping (
  shard_id INT PRIMARY KEY COMMENT 'Mã shard',
  shard_name VARCHAR(50) NOT NULL COMMENT 'Tên shard',
  province_range VARCHAR(200) NOT NULL COMMENT 'Danh sách tỉnh phục vụ (dùng để xác định shard)',
  spoke_host VARCHAR(100) NOT NULL COMMENT 'Hostname của spoke MySQL',
  spoke_port INT NOT NULL DEFAULT 3306 COMMENT 'Port của spoke',
  spoke_db VARCHAR(100) NOT NULL DEFAULT 'shard_db' COMMENT 'Database name trên spoke',
  spoke_user VARCHAR(50) NOT NULL DEFAULT 'root' COMMENT 'User kết nối tới spoke',
  spoke_password VARCHAR(100) NOT NULL COMMENT 'Password kết nối tới spoke',
  status ENUM('active', 'inactive') DEFAULT 'active' COMMENT 'Trạng thái shard',
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY unique_host_port (spoke_host, spoke_port)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
COMMENT='Mapping giữa shard logic và physical spoke database';

-- 2.2 Sharding Rules Table
-- Lưu règle xác định một record thuộc shard nào
CREATE TABLE sharding_rules (
  rule_id INT AUTO_INCREMENT PRIMARY KEY COMMENT 'Mã rule',
  table_name VARCHAR(100) NOT NULL COMMENT 'Tên bảng được shard',
  sharding_key VARCHAR(100) NOT NULL COMMENT 'Column dùng làm sharding key (VD: Province)',
  shard_id INT NOT NULL COMMENT 'Shard target',
  rule_condition VARCHAR(500) NOT NULL COMMENT 'Điều kiện WHERE (VD: Province IN ("Ha Noi", "Ha Giang"))',
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (shard_id) REFERENCES shard_mapping(shard_id),
  UNIQUE KEY unique_rule (table_name, shard_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
COMMENT='Quy tắc phân mảnh dữ liệu';

-- 2.3 Query Log Table (Optional - for monitoring)
CREATE TABLE query_log (
  log_id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT 'Mã log',
  query_text LONGTEXT COMMENT 'Query được thực hiện',
  source_shard INT COMMENT 'Shard nào được query',
  execution_time_ms INT COMMENT 'Thời gian thực hiện (ms)',
  status ENUM('success', 'error', 'timeout') DEFAULT 'success' COMMENT 'Kết quả query',
  error_message VARCHAR(500) COMMENT 'Nếu có lỗi',
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (source_shard) REFERENCES shard_mapping(shard_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
COMMENT='Log các query phân tán';

CREATE TABLE distributed_transaction_log (
  log_id BIGINT AUTO_INCREMENT PRIMARY KEY,
  transaction_id VARCHAR(30) NOT NULL,
  source_account_id VARCHAR(10) NOT NULL,
  source_region VARCHAR(10) NOT NULL,
  target_account_id VARCHAR(10) NOT NULL,
  target_region VARCHAR(10) NOT NULL,
  amount DECIMAL(15, 2) NOT NULL,
  status ENUM('Preparing', 'Prepared', 'CommitPending', 'Committed', 'RolledBack', 'Failed') NOT NULL,
  source_xa_id VARCHAR(80),
  target_xa_id VARCHAR(80),
  source_prepared BOOLEAN NOT NULL DEFAULT FALSE,
  target_prepared BOOLEAN NOT NULL DEFAULT FALSE,
  source_committed BOOLEAN NOT NULL DEFAULT FALSE,
  target_committed BOOLEAN NOT NULL DEFAULT FALSE,
  error_message VARCHAR(500),
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  INDEX idx_dtx_transaction_id (transaction_id),
  INDEX idx_dtx_created_at (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
COMMENT='Audit log cho giao dịch chuyển tiền liên chi nhánh dùng 2PC';

-- ============================================================
-- 3. FEDERATED TABLES (Kết nối tới Spoke 1 - North Region)
-- ============================================================

-- 3.1 Branch - Spoke 1
CREATE TABLE branches_spoke1 (
  BranchID VARCHAR(10) PRIMARY KEY COMMENT 'Mã chi nhánh',
  BranchName VARCHAR(100) NOT NULL COMMENT 'Tên chi nhánh',
  Address VARCHAR(200) COMMENT 'Địa chỉ',
  PhoneNumber VARCHAR(15) COMMENT 'Số điện thoại',
  Province VARCHAR(100) NOT NULL COMMENT 'Tỉnh/thành phố',
  CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UpdatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=FEDERATED 
CONNECTION='mysql://root:password@spoke1-mysql:3306/shard_db/branches'
COMMENT='Virtual table - Branches tại Spoke 1 (North)';

-- 3.2 Customer - Spoke 1
CREATE TABLE customers_spoke1 (
  CustomerID VARCHAR(10) PRIMARY KEY COMMENT 'Mã khách hàng',
  FullName VARCHAR(100) NOT NULL COMMENT 'Họ tên',
  BirthDate DATE COMMENT 'Ngày sinh',
  Gender ENUM('M', 'F') COMMENT 'Giới tính',
  Address VARCHAR(200) COMMENT 'Địa chỉ',
  PhoneNumber VARCHAR(15) COMMENT 'Số điện thoại',
  IdentityNumber VARCHAR(20) UNIQUE COMMENT 'Số CCCD/CMND',
  Email VARCHAR(100) COMMENT 'Email',
  BranchID VARCHAR(10) COMMENT 'Chi nhánh quản lý',
  CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UpdatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=FEDERATED 
CONNECTION='mysql://root:password@spoke1-mysql:3306/shard_db/customers'
COMMENT='Virtual table - Customers tại Spoke 1';

-- 3.3 Account - Spoke 1
CREATE TABLE accounts_spoke1 (
  AccountID VARCHAR(10) PRIMARY KEY COMMENT 'Mã tài khoản',
  AccountNumber VARCHAR(20) UNIQUE NOT NULL COMMENT 'Số tài khoản',
  CustomerID VARCHAR(10) NOT NULL COMMENT 'Khách hàng sở hữu',
  BranchID VARCHAR(10) NOT NULL COMMENT 'Chi nhánh quản lý',
  AccountType ENUM('Savings', 'Checking', 'Investment') DEFAULT 'Savings' COMMENT 'Loại tài khoản',
  OpenDate DATE NOT NULL COMMENT 'Ngày mở tài khoản',
  Balance DECIMAL(15, 2) NOT NULL DEFAULT 0 COMMENT 'Số dư hiện tại',
  Status ENUM('Active', 'Closed', 'Suspended') DEFAULT 'Active' COMMENT 'Trạng thái',
  CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UpdatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=FEDERATED 
CONNECTION='mysql://root:password@spoke1-mysql:3306/shard_db/accounts'
COMMENT='Virtual table - Accounts tại Spoke 1';

-- 3.4 Staff - Spoke 1
CREATE TABLE staff_spoke1 (
  StaffID VARCHAR(10) PRIMARY KEY COMMENT 'Mã nhân viên',
  FullName VARCHAR(100) NOT NULL COMMENT 'Họ tên',
  BirthDate DATE COMMENT 'Ngày sinh',
  PhoneNumber VARCHAR(15) COMMENT 'Số điện thoại',
  BranchID VARCHAR(10) NOT NULL COMMENT 'Chi nhánh làm việc',
  Position VARCHAR(50) COMMENT 'Chức vụ',
  Role VARCHAR(50) COMMENT 'Vai trò/quyền hạn',
  CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UpdatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=FEDERATED 
CONNECTION='mysql://root:password@spoke1-mysql:3306/shard_db/staff'
COMMENT='Virtual table - Staff tại Spoke 1';

-- 3.5 TransactionType - Spoke 1
CREATE TABLE transaction_types_spoke1 (
  TypeID INT PRIMARY KEY COMMENT 'Mã loại giao dịch',
  TypeName VARCHAR(50) NOT NULL COMMENT 'Tên loại',
  Description VARCHAR(200) COMMENT 'Mô tả',
  CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=FEDERATED 
CONNECTION='mysql://root:password@spoke1-mysql:3306/shard_db/transaction_types'
COMMENT='Virtual table - Transaction types tại Spoke 1';

-- 3.6 Transaction - Spoke 1
CREATE TABLE transactions_spoke1 (
  TransactionID VARCHAR(20) PRIMARY KEY COMMENT 'Mã giao dịch',
  TypeID INT COMMENT 'Loại giao dịch',
  SourceAccountID VARCHAR(10) COMMENT 'Tài khoản nguồn',
  TargetAccountID VARCHAR(10) COMMENT 'Tài khoản đích (nếu có)',
  Amount DECIMAL(15, 2) NOT NULL COMMENT 'Số tiền',
  BeforeBalance DECIMAL(15, 2) COMMENT 'Số dư trước giao dịch',
  AfterBalance DECIMAL(15, 2) COMMENT 'Số dư sau giao dịch',
  Description VARCHAR(200) COMMENT 'Nội dung giao dịch',
  Status ENUM('Pending', 'Success', 'Failed', 'Canceled') DEFAULT 'Pending' COMMENT 'Trạng thái',
  SourceBranchID VARCHAR(10) NOT NULL COMMENT 'Chi nhánh nguồn',
  TargetBranchID VARCHAR(10) COMMENT 'Chi nhánh đích (nếu là chuyển khác chi nhánh)',
  StaffID VARCHAR(10) COMMENT 'Nhân viên thực hiện',
  TransactionTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT 'Thời gian giao dịch',
  CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UpdatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  INDEX idx_source_branch (SourceBranchID),
  INDEX idx_target_branch (TargetBranchID),
  INDEX idx_transaction_time (TransactionTime),
  INDEX idx_source_account (SourceAccountID)
) ENGINE=FEDERATED 
CONNECTION='mysql://root:password@spoke1-mysql:3306/shard_db/transactions'
COMMENT='Virtual table - Transactions tại Spoke 1';

-- ============================================================
-- 4. FEDERATED TABLES - SPOKE 2 (Central Region)
-- ============================================================
-- Tương tự Spoke 1, chỉ thay spoke2-mysql

CREATE TABLE branches_spoke2 (
  BranchID VARCHAR(10) PRIMARY KEY,
  BranchName VARCHAR(100) NOT NULL,
  Address VARCHAR(200),
  PhoneNumber VARCHAR(15),
  Province VARCHAR(100) NOT NULL,
  CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UpdatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=FEDERATED 
CONNECTION='mysql://root:password@spoke2-mysql:3306/shard_db/branches';

CREATE TABLE customers_spoke2 (
  CustomerID VARCHAR(10) PRIMARY KEY,
  FullName VARCHAR(100) NOT NULL,
  BirthDate DATE,
  Gender ENUM('M', 'F'),
  Address VARCHAR(200),
  PhoneNumber VARCHAR(15),
  IdentityNumber VARCHAR(20) UNIQUE,
  Email VARCHAR(100),
  BranchID VARCHAR(10),
  CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UpdatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=FEDERATED 
CONNECTION='mysql://root:password@spoke2-mysql:3306/shard_db/customers';

CREATE TABLE accounts_spoke2 (
  AccountID VARCHAR(10) PRIMARY KEY,
  AccountNumber VARCHAR(20) UNIQUE NOT NULL,
  CustomerID VARCHAR(10) NOT NULL,
  BranchID VARCHAR(10) NOT NULL,
  AccountType ENUM('Savings', 'Checking', 'Investment') DEFAULT 'Savings',
  OpenDate DATE NOT NULL,
  Balance DECIMAL(15, 2) NOT NULL DEFAULT 0,
  Status ENUM('Active', 'Closed', 'Suspended') DEFAULT 'Active',
  CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UpdatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=FEDERATED 
CONNECTION='mysql://root:password@spoke2-mysql:3306/shard_db/accounts';

CREATE TABLE staff_spoke2 (
  StaffID VARCHAR(10) PRIMARY KEY,
  FullName VARCHAR(100) NOT NULL,
  BirthDate DATE,
  PhoneNumber VARCHAR(15),
  BranchID VARCHAR(10) NOT NULL,
  Position VARCHAR(50),
  Role VARCHAR(50),
  CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UpdatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=FEDERATED 
CONNECTION='mysql://root:password@spoke2-mysql:3306/shard_db/staff';

CREATE TABLE transaction_types_spoke2 (
  TypeID INT PRIMARY KEY,
  TypeName VARCHAR(50) NOT NULL,
  Description VARCHAR(200),
  CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=FEDERATED 
CONNECTION='mysql://root:password@spoke2-mysql:3306/shard_db/transaction_types';

CREATE TABLE transactions_spoke2 (
  TransactionID VARCHAR(20) PRIMARY KEY,
  TypeID INT,
  SourceAccountID VARCHAR(10),
  TargetAccountID VARCHAR(10),
  Amount DECIMAL(15, 2) NOT NULL,
  BeforeBalance DECIMAL(15, 2),
  AfterBalance DECIMAL(15, 2),
  Description VARCHAR(200),
  Status ENUM('Pending', 'Success', 'Failed', 'Canceled') DEFAULT 'Pending',
  SourceBranchID VARCHAR(10) NOT NULL,
  TargetBranchID VARCHAR(10),
  StaffID VARCHAR(10),
  TransactionTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UpdatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  INDEX idx_source_branch (SourceBranchID),
  INDEX idx_target_branch (TargetBranchID),
  INDEX idx_transaction_time (TransactionTime),
  INDEX idx_source_account (SourceAccountID)
) ENGINE=FEDERATED 
CONNECTION='mysql://root:password@spoke2-mysql:3306/shard_db/transactions';

-- ============================================================
-- 5. FEDERATED TABLES - SPOKE 3 (South Region)
-- ============================================================

CREATE TABLE branches_spoke3 (
  BranchID VARCHAR(10) PRIMARY KEY,
  BranchName VARCHAR(100) NOT NULL,
  Address VARCHAR(200),
  PhoneNumber VARCHAR(15),
  Province VARCHAR(100) NOT NULL,
  CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UpdatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=FEDERATED 
CONNECTION='mysql://root:password@spoke3-mysql:3306/shard_db/branches';

CREATE TABLE customers_spoke3 (
  CustomerID VARCHAR(10) PRIMARY KEY,
  FullName VARCHAR(100) NOT NULL,
  BirthDate DATE,
  Gender ENUM('M', 'F'),
  Address VARCHAR(200),
  PhoneNumber VARCHAR(15),
  IdentityNumber VARCHAR(20) UNIQUE,
  Email VARCHAR(100),
  BranchID VARCHAR(10),
  CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UpdatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=FEDERATED 
CONNECTION='mysql://root:password@spoke3-mysql:3306/shard_db/customers';

CREATE TABLE accounts_spoke3 (
  AccountID VARCHAR(10) PRIMARY KEY,
  AccountNumber VARCHAR(20) UNIQUE NOT NULL,
  CustomerID VARCHAR(10) NOT NULL,
  BranchID VARCHAR(10) NOT NULL,
  AccountType ENUM('Savings', 'Checking', 'Investment') DEFAULT 'Savings',
  OpenDate DATE NOT NULL,
  Balance DECIMAL(15, 2) NOT NULL DEFAULT 0,
  Status ENUM('Active', 'Closed', 'Suspended') DEFAULT 'Active',
  CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UpdatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=FEDERATED 
CONNECTION='mysql://root:password@spoke3-mysql:3306/shard_db/accounts';

CREATE TABLE staff_spoke3 (
  StaffID VARCHAR(10) PRIMARY KEY,
  FullName VARCHAR(100) NOT NULL,
  BirthDate DATE,
  PhoneNumber VARCHAR(15),
  BranchID VARCHAR(10) NOT NULL,
  Position VARCHAR(50),
  Role VARCHAR(50),
  CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UpdatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=FEDERATED 
CONNECTION='mysql://root:password@spoke3-mysql:3306/shard_db/staff';

CREATE TABLE transaction_types_spoke3 (
  TypeID INT PRIMARY KEY,
  TypeName VARCHAR(50) NOT NULL,
  Description VARCHAR(200),
  CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=FEDERATED 
CONNECTION='mysql://root:password@spoke3-mysql:3306/shard_db/transaction_types';

CREATE TABLE transactions_spoke3 (
  TransactionID VARCHAR(20) PRIMARY KEY,
  TypeID INT,
  SourceAccountID VARCHAR(10),
  TargetAccountID VARCHAR(10),
  Amount DECIMAL(15, 2) NOT NULL,
  BeforeBalance DECIMAL(15, 2),
  AfterBalance DECIMAL(15, 2),
  Description VARCHAR(200),
  Status ENUM('Pending', 'Success', 'Failed', 'Canceled') DEFAULT 'Pending',
  SourceBranchID VARCHAR(10) NOT NULL,
  TargetBranchID VARCHAR(10),
  StaffID VARCHAR(10),
  TransactionTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UpdatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  INDEX idx_source_branch (SourceBranchID),
  INDEX idx_target_branch (TargetBranchID),
  INDEX idx_transaction_time (TransactionTime),
  INDEX idx_source_account (SourceAccountID)
) ENGINE=FEDERATED 
CONNECTION='mysql://root:password@spoke3-mysql:3306/shard_db/transactions';

-- ============================================================
-- 6. UNION VIEWS (Combine data từ 3 Spokes)
-- ============================================================

CREATE VIEW all_branches AS
SELECT BranchID, BranchName, Address, PhoneNumber, Province
FROM branches_spoke1
UNION
SELECT BranchID, BranchName, Address, PhoneNumber, Province
FROM branches_spoke2
UNION
SELECT BranchID, BranchName, Address, PhoneNumber, Province
FROM branches_spoke3;

CREATE VIEW all_transaction_types AS
SELECT TypeID, TypeName, Description
FROM transaction_types_spoke1
UNION
SELECT TypeID, TypeName, Description
FROM transaction_types_spoke2
UNION
SELECT TypeID, TypeName, Description
FROM transaction_types_spoke3;

CREATE VIEW all_customers AS
SELECT * FROM customers_spoke1
UNION ALL
SELECT * FROM customers_spoke2
UNION ALL
SELECT * FROM customers_spoke3;

CREATE VIEW all_accounts AS
SELECT * FROM accounts_spoke1
UNION ALL
SELECT * FROM accounts_spoke2
UNION ALL
SELECT * FROM accounts_spoke3;

CREATE VIEW all_staff AS
SELECT * FROM staff_spoke1
UNION ALL
SELECT * FROM staff_spoke2
UNION ALL
SELECT * FROM staff_spoke3;

CREATE VIEW all_transactions AS
SELECT * FROM transactions_spoke1
UNION ALL
SELECT * FROM transactions_spoke2
UNION ALL
SELECT * FROM transactions_spoke3;

-- ============================================================
-- 7. INSERT SAMPLE DATA - SHARD MAPPING
-- ============================================================

INSERT INTO shard_mapping (shard_id, shard_name, province_range, spoke_host, spoke_port, spoke_db, spoke_user, spoke_password, status)
VALUES 
  (1, 'Shard_North', 'Hà Nội,Hà Giang,Lào Cai,Tuyên Quang,Cao Bằng,Bắc Kạn,Thái Nguyên,Bắc Giang,Quảng Ninh,Hải Phòng', 'spoke1-mysql', 3306, 'shard_db', 'root', 'password', 'active'),
  (2, 'Shard_Central', 'Thanh Hóa,Nghệ An,Hà Tĩnh,Quảng Bình,Quảng Trị,Thừa Thiên Huế,Đà Nẵng,Quảng Nam,Quảng Ngãi,Bình Định', 'spoke2-mysql', 3306, 'shard_db', 'root', 'password', 'active'),
  (3, 'Shard_South', 'Phú Yên,Khánh Hòa,Lâm Đồng,Bình Thuận,Tây Ninh,Bình Dương,Đồng Nai,Bình Phước,TP.HCM,Long An,Tiền Giang,Vũng Tàu', 'spoke3-mysql', 3306, 'shard_db', 'root', 'password', 'active');

-- ============================================================
-- 8. INSERT SAMPLE DATA - SHARDING RULES
-- ============================================================

INSERT INTO sharding_rules (table_name, sharding_key, shard_id, rule_condition)
VALUES
  ('branches', 'Province', 1, 'Province IN ("Hà Nội","Hà Giang","Lào Cai","Tuyên Quang","Cao Bằng","Bắc Kạn","Thái Nguyên","Bắc Giang","Quảng Ninh","Hải Phòng")'),
  ('branches', 'Province', 2, 'Province IN ("Thanh Hóa","Nghệ An","Hà Tĩnh","Quảng Bình","Quảng Trị","Thừa Thiên Huế","Đà Nẵng","Quảng Nam","Quảng Ngãi","Bình Định")'),
  ('branches', 'Province', 3, 'Province IN ("Phú Yên","Khánh Hòa","Lâm Đồng","Bình Thuận","Tây Ninh","Bình Dương","Đồng Nai","Bình Phước","TP.HCM","Long An","Tiền Giang","Vũng Tàu")'),
  
  ('customers', 'BranchID', 1, 'BranchID LIKE "B0[1-3]%"'),
  ('customers', 'BranchID', 2, 'BranchID LIKE "B0[4-6]%"'),
  ('customers', 'BranchID', 3, 'BranchID LIKE "B0[7-9]%"'),
  
  ('accounts', 'BranchID', 1, 'BranchID LIKE "B0[1-3]%"'),
  ('accounts', 'BranchID', 2, 'BranchID LIKE "B0[4-6]%"'),
  ('accounts', 'BranchID', 3, 'BranchID LIKE "B0[7-9]%"'),
  
  ('transactions', 'SourceBranchID', 1, 'SourceBranchID LIKE "B0[1-3]%"'),
  ('transactions', 'SourceBranchID', 2, 'SourceBranchID LIKE "B0[4-6]%"'),
  ('transactions', 'SourceBranchID', 3, 'SourceBranchID LIKE "B0[7-9]%"');

-- ============================================================
-- 9. CREATE TRANSACTION_TYPES (Shared - insert tất cả spokes)
-- ============================================================
-- Thêm sau khi spoke databases được tạo

COMMIT;

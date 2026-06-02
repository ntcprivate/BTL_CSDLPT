-- ============================================================
-- DISTRIBUTED BANKING SYSTEM - SPOKE 1 DATABASE (NORTH)
-- Purpose: Shard 1 Database for North Region
-- Contains: Branches, Customers, Accounts, Staff, Transactions
-- ============================================================
SET NAMES 'utf8mb4';
SET CHARACTER SET utf8mb4;
-- Drop & Create Database
DROP DATABASE IF EXISTS shard_db;
CREATE DATABASE shard_db 
  CHARACTER SET utf8mb4 
  COLLATE utf8mb4_unicode_ci;

USE shard_db;

-- ============================================================
-- 1. CREATE TABLES
-- ============================================================

-- 1.1 Branch Table
CREATE TABLE branches (
  BranchID VARCHAR(10) PRIMARY KEY COMMENT 'Mã chi nhánh',
  BranchName VARCHAR(100) NOT NULL COMMENT 'Tên chi nhánh',
  Address VARCHAR(200) COMMENT 'Địa chỉ',
  PhoneNumber VARCHAR(15) COMMENT 'Số điện thoại',
  Province VARCHAR(100) NOT NULL COMMENT 'Tỉnh/thành phố',
  CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UpdatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY unique_phone (PhoneNumber),
  INDEX idx_province (Province)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
COMMENT='Chi nhánh ngân hàng - Vùng Bắc (Spoke 1)';

-- 1.2 Customer Table
CREATE TABLE customers (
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
  UpdatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  FOREIGN KEY (BranchID) REFERENCES branches(BranchID),
  INDEX idx_branch_id (BranchID),
  INDEX idx_identity_number (IdentityNumber),
  INDEX idx_email (Email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
COMMENT='Khách hàng - Vùng Bắc';

-- 1.3 Account Table
CREATE TABLE accounts (
  AccountID VARCHAR(10) PRIMARY KEY COMMENT 'Mã tài khoản',
  AccountNumber VARCHAR(20) UNIQUE NOT NULL COMMENT 'Số tài khoản',
  CustomerID VARCHAR(10) NOT NULL COMMENT 'Khách hàng sở hữu',
  BranchID VARCHAR(10) NOT NULL COMMENT 'Chi nhánh quản lý',
  AccountType ENUM('Savings', 'Checking', 'Investment') DEFAULT 'Savings' COMMENT 'Loại tài khoản',
  OpenDate DATE NOT NULL COMMENT 'Ngày mở tài khoản',
  Balance DECIMAL(15, 2) NOT NULL DEFAULT 0 COMMENT 'Số dư hiện tại',
  Status ENUM('Active', 'Closed', 'Suspended') DEFAULT 'Active' COMMENT 'Trạng thái',
  CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UpdatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  FOREIGN KEY (CustomerID) REFERENCES customers(CustomerID) ON DELETE RESTRICT,
  FOREIGN KEY (BranchID) REFERENCES branches(BranchID),
  INDEX idx_customer_id (CustomerID),
  INDEX idx_branch_id (BranchID),
  INDEX idx_account_number (AccountNumber),
  INDEX idx_status (Status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
COMMENT='Tài khoản ngân hàng - Vùng Bắc';

-- 1.4 Staff Table
CREATE TABLE staff (
  StaffID VARCHAR(10) PRIMARY KEY COMMENT 'Mã nhân viên',
  FullName VARCHAR(100) NOT NULL COMMENT 'Họ tên',
  BirthDate DATE COMMENT 'Ngày sinh',
  PhoneNumber VARCHAR(15) COMMENT 'Số điện thoại',
  BranchID VARCHAR(10) NOT NULL COMMENT 'Chi nhánh làm việc',
  Position VARCHAR(50) COMMENT 'Chức vụ',
  Role VARCHAR(50) COMMENT 'Vai trò/quyền hạn',
  CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UpdatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  FOREIGN KEY (BranchID) REFERENCES branches(BranchID),
  INDEX idx_branch_id (BranchID),
  INDEX idx_role (Role)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
COMMENT='Nhân viên ngân hàng - Vùng Bắc';

-- 1.5 Transaction Type Table (Shared across all spokes)
CREATE TABLE transaction_types (
  TypeID INT PRIMARY KEY COMMENT 'Mã loại giao dịch',
  TypeName VARCHAR(50) NOT NULL COMMENT 'Tên loại',
  Description VARCHAR(200) COMMENT 'Mô tả',
  CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY unique_type_name (TypeName)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
COMMENT='Loại giao dịch';

-- 1.6 Transaction Table
CREATE TABLE transactions (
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
  TargetBranchID VARCHAR(10) COMMENT 'Chi nhánh đích (chuyển khác chi nhánh)',
  StaffID VARCHAR(10) COMMENT 'Nhân viên thực hiện',
  TransactionTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT 'Thời gian giao dịch',
  CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UpdatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  FOREIGN KEY (TypeID) REFERENCES transaction_types(TypeID),
  FOREIGN KEY (SourceAccountID) REFERENCES accounts(AccountID),
  FOREIGN KEY (TargetAccountID) REFERENCES accounts(AccountID),
  FOREIGN KEY (SourceBranchID) REFERENCES branches(BranchID),
  FOREIGN KEY (TargetBranchID) REFERENCES branches(BranchID),
  FOREIGN KEY (StaffID) REFERENCES staff(StaffID),
  INDEX idx_source_account (SourceAccountID),
  INDEX idx_target_account (TargetAccountID),
  INDEX idx_source_branch (SourceBranchID),
  INDEX idx_target_branch (TargetBranchID),
  INDEX idx_transaction_time (TransactionTime),
  INDEX idx_status (Status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
COMMENT='Giao dịch ngân hàng - Vùng Bắc';

-- ============================================================
-- 2. INSERT SAMPLE DATA - BRANCHES (Replicated across all spokes)
-- ============================================================

INSERT INTO branches (BranchID, BranchName, Address, PhoneNumber, Province)
VALUES
  ('B001', 'Chi nhánh Hà Nội', '123 Đường Trang Tiền, Quận Hoàn Kiếm', '024-3936-8666', 'Hà Nội'),
  ('B002', 'Chi nhánh Hải Phòng', '456 Đường Trần Hưng Đạo, Quận Hồng Bàng', '0225-3849-999', 'Hải Phòng'),
  ('B003', 'Chi nhánh Lào Cai', '789 Đường Phan Bội Châu, TP Lào Cai', '0214-3820-555', 'Lào Cai'),
  ('B004', 'Chi nhánh Huế', '111 Đường Nguyễn Huệ, TP Huế', '0234-3820-666', 'Thừa Thiên Huế'),
  ('B005', 'Chi nhánh Đà Nẵng', '222 Đường Trần Phú, TP Đà Nẵng', '0236-3822-888', 'Đà Nẵng'),
  ('B006', 'Chi nhánh Quy Nhơn', '333 Đường Nguyễn Tất Thành, TP Quy Nhơn', '0256-3815-555', 'Bình Định'),
  ('B007', 'Chi nhánh TP. HCM', '777 Đường Nguyễn Huệ, Quận 1, TP HCM', '028-3821-8888', 'TP.HCM'),
  ('B008', 'Chi nhánh Bình Dương', '888 Đường Tân Sơn Nhất, TP Thủ Dầu Một', '0274-3890-555', 'Bình Dương'),
  ('B009', 'Chi nhánh Vũng Tàu', '999 Đường Trần Phú, TP Vũng Tàu', '0254-3825-999', 'Vũng Tàu');

-- ============================================================
-- 3. INSERT SAMPLE DATA - CUSTOMERS (North Region)
-- ============================================================

INSERT INTO customers (CustomerID, FullName, BirthDate, Gender, Address, PhoneNumber, IdentityNumber, Email, BranchID)
VALUES
  ('CUS001', 'Nguyễn Văn A', '1990-05-15', 'M', '123 Phố Huế, Hà Nội', '0912345678', '001234567890', 'a@gmail.com', 'B001'),
  ('CUS002', 'Trần Thị B', '1992-08-22', 'F', '456 Đường Lý Thái Tổ, Hà Nội', '0923456789', '001234567891', 'b@gmail.com', 'B001'),
  ('CUS003', 'Phạm Văn C', '1988-11-10', 'M', '789 Đường Trần Hưng Đạo, Hải Phòng', '0934567890', '001234567892', 'c@gmail.com', 'B002'),
  ('CUS004', 'Hoàng Thị D', '1995-03-18', 'F', '321 Đường Phan Bội Châu, Lào Cai', '0945678901', '001234567893', 'd@gmail.com', 'B003'),
  ('CUS005', 'Đỗ Văn E', '1991-07-25', 'M', '654 Phố Cầu Giấy, Hà Nội', '0956789012', '001234567894', 'e@gmail.com', 'B001'),
  ('CUS006', 'Vũ Thị F', '1993-09-30', 'F', '987 Đường Đinh Tiên Hoàng, Hải Phòng', '0967890123', '001234567895', 'f@gmail.com', 'B002'),
  ('CUS007', 'Bùi Văn G', '1989-12-05', 'M', '147 Đường Quang Trung, Lào Cai', '0978901234', '001234567896', 'g@gmail.com', 'B003'),
  ('CUS008', 'Lê Thị H', '1994-02-14', 'F', '258 Phố Nguyễn Du, Hà Nội', '0989012345', '001234567897', 'h@gmail.com', 'B001'),
  ('CUS009', 'Phan Văn I', '1992-04-20', 'M', '369 Đường Ngô Gia Tự, Hải Phòng', '0990123456', '001234567898', 'i@gmail.com', 'B002'),
  ('CUS010', 'Tạ Thị J', '1996-06-11', 'F', '741 Đường Độc Lập, Lào Cai', '0901234567', '001234567899', 'j@gmail.com', 'B003');

-- ============================================================
-- 4. INSERT SAMPLE DATA - ACCOUNTS (North Region)
-- ============================================================

INSERT INTO accounts (AccountID, AccountNumber, CustomerID, BranchID, AccountType, OpenDate, Balance, Status)
VALUES
  ('ACC001', 'SB001001', 'CUS001', 'B001', 'Savings', '2023-01-15', 50000000, 'Active'),
  ('ACC002', 'CK001001', 'CUS001', 'B001', 'Checking', '2023-02-20', 10000000, 'Active'),
  ('ACC003', 'SB001002', 'CUS002', 'B001', 'Savings', '2023-03-10', 75000000, 'Active'),
  ('ACC004', 'SB002001', 'CUS003', 'B002', 'Savings', '2023-04-05', 30000000, 'Active'),
  ('ACC005', 'CK002001', 'CUS003', 'B002', 'Checking', '2023-05-12', 5000000, 'Active'),
  ('ACC006', 'SB002002', 'CUS004', 'B002', 'Savings', '2023-06-18', 45000000, 'Active'),
  ('ACC007', 'SB003001', 'CUS005', 'B003', 'Savings', '2023-07-22', 60000000, 'Active'),
  ('ACC008', 'INV001001', 'CUS006', 'B003', 'Investment', '2023-08-30', 100000000, 'Active'),
  ('ACC009', 'SB003002', 'CUS007', 'B003', 'Savings', '2023-09-15', 25000000, 'Active'),
  ('ACC010', 'CK001002', 'CUS002', 'B001', 'Checking', '2023-10-20', 8000000, 'Active'),
  ('ACC011', 'SB001003', 'CUS005', 'B001', 'Savings', '2023-11-05', 120000000, 'Active'),
  ('ACC012', 'SB002003', 'CUS008', 'B002', 'Savings', '2023-12-01', 35000000, 'Active'),
  ('ACC013', 'SB003003', 'CUS009', 'B003', 'Savings', '2024-01-10', 55000000, 'Active'),
  ('ACC014', 'INV002001', 'CUS010', 'B001', 'Investment', '2024-02-15', 80000000, 'Active'),
  ('ACC015', 'CK003001', 'CUS004', 'B003', 'Checking', '2024-03-20', 15000000, 'Active');

-- ============================================================
-- 5. INSERT SAMPLE DATA - STAFF (North Region)
-- ============================================================

INSERT INTO staff (StaffID, FullName, BirthDate, PhoneNumber, BranchID, Position, Role)
VALUES
  ('ST001', 'Lý Văn An', '1985-03-10', '0911111111', 'B001', 'Trưởng chi nhánh', 'Manager'),
  ('ST002', 'Trương Thị Bình', '1987-05-15', '0922222222', 'B001', 'Giao dịch viên', 'Teller'),
  ('ST003', 'Đinh Văn Chi', '1989-07-20', '0933333333', 'B001', 'Giao dịch viên', 'Teller'),
  ('ST004', 'Bạch Thị Dương', '1986-09-25', '0944444444', 'B002', 'Trưởng chi nhánh', 'Manager'),
  ('ST005', 'Ngô Văn Ẩu', '1988-11-30', '0955555555', 'B002', 'Giao dịch viên', 'Teller'),
  ('ST006', 'Sơn Thị Huyền', '1990-01-08', '0966666666', 'B002', 'Giao dịch viên', 'Teller'),
  ('ST007', 'Tô Văn Kiên', '1987-04-12', '0977777777', 'B003', 'Trưởng chi nhánh', 'Manager'),
  ('ST008', 'Vân Thị Liên', '1989-06-18', '0988888888', 'B003', 'Giao dịch viên', 'Teller'),
  ('ST009', 'Khoa Văn Minh', '1991-08-22', '0999999999', 'B003', 'Giao dịch viên', 'Teller'),
  ('ST010', 'Hiền Thị Nhi', '1988-10-28', '0900000000', 'B001', 'Quản lý tín dụng', 'Officer');

-- ============================================================
-- 6. INSERT SAMPLE DATA - TRANSACTION TYPES (Shared across all spokes)
-- ============================================================

INSERT INTO transaction_types (TypeID, TypeName, Description)
VALUES
  (1, 'Deposit', 'Gửi tiền'),
  (2, 'Withdrawal', 'Rút tiền'),
  (3, 'Transfer_Internal', 'Chuyển tiền nội bộ'),
  (4, 'Transfer_InterBranch', 'Chuyển tiền khác chi nhánh'),
  (5, 'Fee', 'Phí dịch vụ'),
  (6, 'Interest', 'Lãi suất');

-- ============================================================
-- 7. INSERT SAMPLE DATA - TRANSACTIONS (North Region)
-- ============================================================

INSERT INTO transactions (TransactionID, TypeID, SourceAccountID, TargetAccountID, Amount, BeforeBalance, AfterBalance, Description, Status, SourceBranchID, TargetBranchID, StaffID, TransactionTime)
VALUES
  ('TRX001', 1, 'ACC001', NULL, 5000000, 50000000, 55000000, 'Gửi tiền mặt', 'Success', 'B001', NULL, 'ST002', '2024-01-10 09:30:00'),
  ('TRX002', 2, 'ACC001', NULL, 2000000, 55000000, 53000000, 'Rút tiền mặt', 'Success', 'B001', NULL, 'ST003', '2024-01-10 10:15:00'),
  ('TRX003', 3, 'ACC001', 'ACC002', 3000000, 53000000, 50000000, 'Chuyển tiền nội bộ', 'Success', 'B001', NULL, 'ST002', '2024-01-10 11:00:00'),
  ('TRX004', 4, 'ACC002', 'ACC004', 1000000, 10000000, 9000000, 'Chuyển tiền khác chi nhánh', 'Success', 'B001', 'B002', 'ST002', '2024-01-11 09:00:00'),
  ('TRX005', 1, 'ACC004', NULL, 2000000, 30000000, 32000000, 'Gửi tiền mặt', 'Success', 'B002', NULL, 'ST005', '2024-01-11 10:30:00'),
  ('TRX006', 5, 'ACC005', NULL, 50000, 5000000, 4950000, 'Phí dịch vụ hàng tháng', 'Success', 'B002', NULL, 'ST006', '2024-01-15 08:00:00'),
  ('TRX007', 4, 'ACC007', 'ACC003', 5000000, 60000000, 55000000, 'Chuyển tiền khác chi nhánh', 'Success', 'B003', 'B001', 'ST008', '2024-01-16 09:15:00'),
  ('TRX008', 2, 'ACC008', NULL, 10000000, 100000000, 90000000, 'Rút tiền mặt lớn', 'Success', 'B003', NULL, 'ST009', '2024-01-16 14:00:00'),
  ('TRX009', 3, 'ACC003', 'ACC010', 2000000, 75000000, 73000000, 'Chuyển tiền nội bộ', 'Success', 'B001', NULL, 'ST003', '2024-01-17 10:30:00'),
  ('TRX010', 1, 'ACC011', NULL, 8000000, 120000000, 128000000, 'Gửi tiền lương', 'Success', 'B001', NULL, 'ST002', '2024-01-18 09:00:00');

-- ============================================================
-- 8. CREATE INDEXES FOR PERFORMANCE
-- ============================================================

CREATE INDEX idx_transactions_created ON transactions(CreatedAt);
CREATE INDEX idx_accounts_branch_customer ON accounts(BranchID, CustomerID);
CREATE INDEX idx_customers_branch ON customers(BranchID);
CREATE INDEX idx_transactions_amount ON transactions(Amount);

-- ============================================================
-- 9. SET AUTOCOMMIT AND COMMIT
-- ============================================================

COMMIT;

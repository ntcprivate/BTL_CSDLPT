-- ============================================================
-- DISTRIBUTED BANKING SYSTEM - SPOKE 3 DATABASE (SOUTH)
-- Purpose: Shard 3 Database for South Region
-- Contains: Branches, Customers, Accounts, Staff, Transactions
-- ============================================================
SET NAMES 'utf8mb4';
SET CHARACTER SET utf8mb4;
DROP DATABASE IF EXISTS shard_db;
CREATE DATABASE shard_db 
  CHARACTER SET utf8mb4 
  COLLATE utf8mb4_unicode_ci;

USE shard_db;

-- ============================================================
-- 1. CREATE TABLES (Identical structure to Spoke 1 & 2)
-- ============================================================

CREATE TABLE branches (
  BranchID VARCHAR(10) PRIMARY KEY,
  BranchName VARCHAR(100) NOT NULL,
  Address VARCHAR(200),
  PhoneNumber VARCHAR(15),
  Province VARCHAR(100) NOT NULL,
  CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UpdatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY unique_phone (PhoneNumber),
  INDEX idx_province (Province)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
COMMENT='Chi nhánh ngân hàng - Vùng Nam (Spoke 3)';

CREATE TABLE customers (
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
  UpdatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  FOREIGN KEY (BranchID) REFERENCES branches(BranchID),
  INDEX idx_branch_id (BranchID),
  INDEX idx_identity_number (IdentityNumber),
  INDEX idx_email (Email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
COMMENT='Khách hàng - Vùng Nam';

CREATE TABLE accounts (
  AccountID VARCHAR(10) PRIMARY KEY,
  AccountNumber VARCHAR(20) UNIQUE NOT NULL,
  CustomerID VARCHAR(10) NOT NULL,
  BranchID VARCHAR(10) NOT NULL,
  AccountType ENUM('Savings', 'Checking', 'Investment') DEFAULT 'Savings',
  OpenDate DATE NOT NULL,
  Balance DECIMAL(15, 2) NOT NULL DEFAULT 0,
  Status ENUM('Active', 'Closed', 'Suspended') DEFAULT 'Active',
  CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UpdatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  FOREIGN KEY (CustomerID) REFERENCES customers(CustomerID) ON DELETE RESTRICT,
  FOREIGN KEY (BranchID) REFERENCES branches(BranchID),
  INDEX idx_customer_id (CustomerID),
  INDEX idx_branch_id (BranchID),
  INDEX idx_account_number (AccountNumber),
  INDEX idx_status (Status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
COMMENT='Tài khoản ngân hàng - Vùng Nam';

CREATE TABLE staff (
  StaffID VARCHAR(10) PRIMARY KEY,
  FullName VARCHAR(100) NOT NULL,
  BirthDate DATE,
  PhoneNumber VARCHAR(15),
  BranchID VARCHAR(10) NOT NULL,
  Position VARCHAR(50),
  Role VARCHAR(50),
  CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UpdatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  FOREIGN KEY (BranchID) REFERENCES branches(BranchID),
  INDEX idx_branch_id (BranchID),
  INDEX idx_role (Role)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
COMMENT='Nhân viên ngân hàng - Vùng Nam';

CREATE TABLE transaction_types (
  TypeID INT PRIMARY KEY,
  TypeName VARCHAR(50) NOT NULL,
  Description VARCHAR(200),
  CreatedAt TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY unique_type_name (TypeName)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
COMMENT='Loại giao dịch';

CREATE TABLE transactions (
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
COMMENT='Giao dịch ngân hàng - Vùng Nam';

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
-- 3. INSERT SAMPLE DATA - CUSTOMERS (South Region)
-- ============================================================

INSERT INTO customers (CustomerID, FullName, BirthDate, Gender, Address, PhoneNumber, IdentityNumber, Email, BranchID)
VALUES
  ('CUS021', 'Trần Văn F', '1991-01-10', 'M', '777 Đường Nguyễn Huệ, TP HCM', '0911111113', '001234567910', 'f2@gmail.com', 'B007'),
  ('CUS022', 'Lê Thị G', '1993-03-17', 'F', '888 Đường Tân Sơn Nhất, Bình Dương', '0922222224', '001234567911', 'g2@gmail.com', 'B008'),
  ('CUS023', 'Phạm Văn H', '1990-05-24', 'M', '999 Đường Trần Phú, Vũng Tàu', '0933333335', '001234567912', 'h2@gmail.com', 'B009'),
  ('CUS024', 'Hoàng Thị I', '1992-07-29', 'F', '1111 Đường Lê Lợi, TP HCM', '0944444446', '001234567913', 'i2@gmail.com', 'B007'),
  ('CUS025', 'Đỗ Văn J', '1989-09-13', 'M', '2222 Đường Võ Văn Kiệt, Bình Dương', '0955555557', '001234567914', 'j2@gmail.com', 'B008'),
  ('CUS026', 'Vũ Thị K', '1994-11-21', 'F', '3333 Đường Phan Xích Long, Vũng Tàu', '0966666668', '001234567915', 'k2@gmail.com', 'B009'),
  ('CUS027', 'Bùi Văn L', '1991-04-06', 'M', '4444 Đường Sư Vạn Hạnh, TP HCM', '0977777779', '001234567916', 'l2@gmail.com', 'B007'),
  ('CUS028', 'Lý Thị M', '1993-06-14', 'F', '5555 Đường Ngã Tư Sở, Bình Dương', '0988888890', '001234567917', 'm2@gmail.com', 'B008'),
  ('CUS029', 'Phan Văn N', '1990-08-19', 'M', '6666 Đường Tạ Uyên, Vũng Tàu', '0999999991', '001234567918', 'n2@gmail.com', 'B009'),
  ('CUS030', 'Tạ Thị O', '1995-10-27', 'F', '7777 Đường Cộng Hòa, TP HCM', '0900000002', '001234567919', 'o2@gmail.com', 'B007');

-- ============================================================
-- 4. INSERT SAMPLE DATA - ACCOUNTS (South Region)
-- ============================================================

INSERT INTO accounts (AccountID, AccountNumber, CustomerID, BranchID, AccountType, OpenDate, Balance, Status)
VALUES
  ('ACC031', 'SB007001', 'CUS021', 'B007', 'Savings', '2023-01-25', 80000000, 'Active'),
  ('ACC032', 'CK007001', 'CUS022', 'B007', 'Checking', '2023-02-28', 25000000, 'Active'),
  ('ACC033', 'SB008001', 'CUS023', 'B008', 'Savings', '2023-03-20', 56000000, 'Active'),
  ('ACC034', 'INV008001', 'CUS024', 'B008', 'Investment', '2023-04-15', 135000000, 'Active'),
  ('ACC035', 'SB009001', 'CUS025', 'B009', 'Savings', '2023-05-22', 48000000, 'Active'),
  ('ACC036', 'CK009001', 'CUS026', 'B009', 'Checking', '2023-06-26', 22000000, 'Active'),
  ('ACC037', 'SB007002', 'CUS027', 'B007', 'Savings', '2023-07-30', 92000000, 'Active'),
  ('ACC038', 'SB008002', 'CUS028', 'B008', 'Savings', '2023-08-05', 61000000, 'Active'),
  ('ACC039', 'INV009001', 'CUS029', 'B009', 'Investment', '2023-09-25', 145000000, 'Active'),
  ('ACC040', 'CK007002', 'CUS030', 'B007', 'Checking', '2023-10-30', 28000000, 'Active'),
  ('ACC041', 'SB008003', 'CUS021', 'B008', 'Savings', '2023-11-12', 76000000, 'Active'),
  ('ACC042', 'SB009002', 'CUS022', 'B009', 'Savings', '2023-12-15', 52000000, 'Active'),
  ('ACC043', 'CK008002', 'CUS023', 'B008', 'Checking', '2024-01-20', 31000000, 'Active'),
  ('ACC044', 'SB007003', 'CUS025', 'B007', 'Savings', '2024-02-22', 105000000, 'Active'),
  ('ACC045', 'INV007001', 'CUS030', 'B007', 'Investment', '2024-03-25', 155000000, 'Active');

-- ============================================================
-- 5. INSERT SAMPLE DATA - STAFF (South Region)
-- ============================================================

INSERT INTO staff (StaffID, FullName, BirthDate, PhoneNumber, BranchID, Position, Role)
VALUES
  ('ST021', 'Đặng Văn P', '1986-05-15', '0911111114', 'B007', 'Trưởng chi nhánh', 'Manager'),
  ('ST022', 'Hồ Thị Q', '1988-07-20', '0922222225', 'B007', 'Giao dịch viên', 'Teller'),
  ('ST023', 'Võ Văn R', '1990-09-25', '0933333336', 'B007', 'Giao dịch viên', 'Teller'),
  ('ST024', 'Dương Thị S', '1987-11-30', '0944444447', 'B008', 'Trưởng chi nhánh', 'Manager'),
  ('ST025', 'Từ Văn T', '1989-01-08', '0955555558', 'B008', 'Giao dịch viên', 'Teller'),
  ('ST026', 'Tiền Thị U', '1991-03-14', '0966666669', 'B008', 'Giao dịch viên', 'Teller'),
  ('ST027', 'Khánh Văn V', '1987-05-18', '0977777780', 'B009', 'Trưởng chi nhánh', 'Manager'),
  ('ST028', 'Hương Thị X', '1989-07-24', '0988888891', 'B009', 'Giao dịch viên', 'Teller'),
  ('ST029', 'Dũng Văn Y', '1991-09-28', '0999999992', 'B009', 'Giao dịch viên', 'Teller'),
  ('ST030', 'Thị Thảo Z', '1990-11-02', '0900000003', 'B008', 'Quản lý tín dụng', 'Officer');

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
-- 7. INSERT SAMPLE DATA - TRANSACTIONS (South Region)
-- ============================================================

INSERT INTO transactions (TransactionID, TypeID, SourceAccountID, TargetAccountID, Amount, BeforeBalance, AfterBalance, Description, Status, SourceBranchID, TargetBranchID, StaffID, TransactionTime)
VALUES
  ('TRX021', 1, 'ACC031', NULL, 6000000, 80000000, 86000000, 'Gửi tiền mặt', 'Success', 'B007', NULL, 'ST022', '2024-01-14 09:30:00'),
  ('TRX022', 3, 'ACC031', 'ACC032', 3500000, 86000000, 82500000, 'Chuyển tiền nội bộ', 'Success', 'B007', NULL, 'ST022', '2024-01-14 10:15:00'),
  ('TRX023', 4, 'ACC032', 'ACC033', 2000000, 25000000, 23000000, 'Chuyển tiền khác chi nhánh', 'Success', 'B007', 'B008', 'ST022', '2024-01-15 09:00:00'),
  ('TRX024', 1, 'ACC033', NULL, 5000000, 56000000, 61000000, 'Gửi tiền mặt', 'Success', 'B008', NULL, 'ST025', '2024-01-15 10:30:00'),
  ('TRX025', 2, 'ACC034', NULL, 7000000, 135000000, 128000000, 'Rút tiền mặt', 'Success', 'B008', NULL, 'ST025', '2024-01-16 11:00:00'),
  ('TRX026', 5, 'ACC035', NULL, 100000, 48000000, 47900000, 'Phí dịch vụ hàng tháng', 'Success', 'B009', NULL, 'ST028', '2024-01-17 08:00:00'),
  ('TRX027', 4, 'ACC036', 'ACC031', 3000000, 22000000, 19000000, 'Chuyển tiền khác chi nhánh', 'Success', 'B009', 'B007', 'ST028', '2024-01-17 09:15:00'),
  ('TRX028', 3, 'ACC037', 'ACC038', 4000000, 92000000, 88000000, 'Chuyển tiền nội bộ', 'Success', 'B007', NULL, 'ST023', '2024-01-18 14:00:00'),
  ('TRX029', 2, 'ACC039', NULL, 12000000, 145000000, 133000000, 'Rút tiền mặt lớn', 'Success', 'B009', NULL, 'ST029', '2024-01-18 10:30:00'),
  ('TRX030', 1, 'ACC040', NULL, 7000000, 28000000, 35000000, 'Gửi tiền lương', 'Success', 'B007', NULL, 'ST022', '2024-01-19 09:00:00');

-- ============================================================
-- 8. CREATE INDEXES FOR PERFORMANCE
-- ============================================================

CREATE INDEX idx_transactions_created ON transactions(CreatedAt);
CREATE INDEX idx_accounts_branch_customer ON accounts(BranchID, CustomerID);
CREATE INDEX idx_customers_branch ON customers(BranchID);
CREATE INDEX idx_transactions_amount ON transactions(Amount);

COMMIT;

-- ============================================================
-- DISTRIBUTED BANKING SYSTEM - SPOKE 2 DATABASE (CENTRAL)
-- Purpose: Shard 2 Database for Central Region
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
-- 1. CREATE TABLES (Identical structure to Spoke 1)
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
COMMENT='Chi nhánh ngân hàng - Vùng Trung (Spoke 2)';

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
COMMENT='Khách hàng - Vùng Trung';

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
COMMENT='Tài khoản ngân hàng - Vùng Trung';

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
COMMENT='Nhân viên ngân hàng - Vùng Trung';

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
COMMENT='Giao dịch ngân hàng - Vùng Trung';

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
-- 3. INSERT SAMPLE DATA - CUSTOMERS (Central Region)
-- ============================================================

INSERT INTO customers (CustomerID, FullName, BirthDate, Gender, Address, PhoneNumber, IdentityNumber, Email, BranchID)
VALUES
  ('CUS011', 'Hà Văn K', '1991-02-12', 'M', '111 Đường Nguyễn Huệ, Huế', '0911111111', '001234567900', 'k@gmail.com', 'B004'),
  ('CUS012', 'Mai Thị Liên', '1993-04-18', 'F', '222 Đường Trần Phú, Đà Nẵng', '0922222222', '001234567901', 'l@gmail.com', 'B005'),
  ('CUS013', 'Lê Văn M', '1990-06-25', 'M', '333 Đường Nguyễn Tất Thành, Quy Nhơn', '0933333333', '001234567902', 'm@gmail.com', 'B006'),
  ('CUS014', 'Ngô Thị Năng', '1992-08-30', 'F', '444 Đường Hùng Vương, Huế', '0944444444', '001234567903', 'n@gmail.com', 'B004'),
  ('CUS015', 'Trịnh Văn O', '1989-10-14', 'M', '555 Đường Lê Lợi, Đà Nẵng', '0955555555', '001234567904', 'o@gmail.com', 'B005'),
  ('CUS016', 'Đặng Thị Phượng', '1994-12-22', 'F', '666 Đường Quang Trung, Quy Nhơn', '0966666666', '001234567905', 'p@gmail.com', 'B006'),
  ('CUS017', 'Hoàng Văn Q', '1991-03-08', 'M', '777 Đường Điện Biên Phủ, Huế', '0977777777', '001234567906', 'q@gmail.com', 'B004'),
  ('CUS018', 'Vũ Thị Rồi', '1993-05-16', 'F', '888 Đường Phan Đình Phùng, Đà Nẵng', '0988888888', '001234567907', 'r@gmail.com', 'B005'),
  ('CUS019', 'Bà Văn S', '1990-07-20', 'M', '999 Đường Tây Sơn, Quy Nhơn', '0999999999', '001234567908', 's@gmail.com', 'B006'),
  ('CUS020', 'Tô Thị Trang', '1995-09-28', 'F', '1010 Đường Quốc Lộ 1A, Huế', '0900000000', '001234567909', 't@gmail.com', 'B004');

-- ============================================================
-- 4. INSERT SAMPLE DATA - ACCOUNTS (Central Region)
-- ============================================================

INSERT INTO accounts (AccountID, AccountNumber, CustomerID, BranchID, AccountType, OpenDate, Balance, Status)
VALUES
  ('ACC016', 'SB004001', 'CUS011', 'B004', 'Savings', '2023-01-20', 45000000, 'Active'),
  ('ACC017', 'CK004001', 'CUS012', 'B004', 'Checking', '2023-02-25', 12000000, 'Active'),
  ('ACC018', 'SB005001', 'CUS013', 'B005', 'Savings', '2023-03-15', 65000000, 'Active'),
  ('ACC019', 'INV005001', 'CUS014', 'B005', 'Investment', '2023-04-10', 95000000, 'Active'),
  ('ACC020', 'SB006001', 'CUS015', 'B006', 'Savings', '2023-05-18', 40000000, 'Active'),
  ('ACC021', 'CK006001', 'CUS016', 'B006', 'Checking', '2023-06-22', 18000000, 'Active'),
  ('ACC022', 'SB004002', 'CUS017', 'B004', 'Savings', '2023-07-25', 72000000, 'Active'),
  ('ACC023', 'SB005002', 'CUS018', 'B005', 'Savings', '2023-08-28', 35000000, 'Active'),
  ('ACC024', 'INV006001', 'CUS019', 'B006', 'Investment', '2023-09-20', 110000000, 'Active'),
  ('ACC025', 'CK004002', 'CUS020', 'B004', 'Checking', '2023-10-25', 9000000, 'Active'),
  ('ACC026', 'SB005003', 'CUS011', 'B005', 'Savings', '2023-11-08', 55000000, 'Active'),
  ('ACC027', 'SB006002', 'CUS012', 'B006', 'Savings', '2023-12-10', 42000000, 'Active'),
  ('ACC028', 'CK005002', 'CUS013', 'B005', 'Checking', '2024-01-15', 20000000, 'Active'),
  ('ACC029', 'SB004003', 'CUS015', 'B004', 'Savings', '2024-02-18', 85000000, 'Active'),
  ('ACC030', 'INV004001', 'CUS020', 'B004', 'Investment', '2024-03-20', 125000000, 'Active');

-- ============================================================
-- 5. INSERT SAMPLE DATA - STAFF (Central Region)
-- ============================================================

INSERT INTO staff (StaffID, FullName, BirthDate, PhoneNumber, BranchID, Position, Role)
VALUES
  ('ST011', 'Cao Văn U', '1986-02-12', '0911111112', 'B004', 'Trưởng chi nhánh', 'Manager'),
  ('ST012', 'Thái Thị V', '1988-04-18', '0922222223', 'B004', 'Giao dịch viên', 'Teller'),
  ('ST013', 'Quốc Văn X', '1990-06-25', '0933333334', 'B004', 'Giao dịch viên', 'Teller'),
  ('ST014', 'Diễu Thị Y', '1987-08-30', '0944444445', 'B005', 'Trưởng chi nhánh', 'Manager'),
  ('ST015', 'Thanh Văn Z', '1989-10-14', '0955555556', 'B005', 'Giao dịch viên', 'Teller'),
  ('ST016', 'Hằng Thị A', '1991-12-22', '0966666667', 'B005', 'Giao dịch viên', 'Teller'),
  ('ST017', 'Dũng Văn B', '1987-03-08', '0977777778', 'B006', 'Trưởng chi nhánh', 'Manager'),
  ('ST018', 'Yến Thị C', '1989-05-16', '0988888889', 'B006', 'Giao dịch viên', 'Teller'),
  ('ST019', 'Rồng Văn D', '1991-07-20', '0999999990', 'B006', 'Giao dịch viên', 'Teller'),
  ('ST020', 'Thảo Thị E', '1990-09-28', '0900000001', 'B005', 'Quản lý tín dụng', 'Officer');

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
-- 7. INSERT SAMPLE DATA - TRANSACTIONS (Central Region)
-- ============================================================

INSERT INTO transactions (TransactionID, TypeID, SourceAccountID, TargetAccountID, Amount, BeforeBalance, AfterBalance, Description, Status, SourceBranchID, TargetBranchID, StaffID, TransactionTime)
VALUES
  ('TRX011', 1, 'ACC016', NULL, 3500000, 45000000, 48500000, 'Gửi tiền mặt', 'Success', 'B004', NULL, 'ST012', '2024-01-12 09:30:00'),
  ('TRX012', 3, 'ACC016', 'ACC017', 2000000, 48500000, 46500000, 'Chuyển tiền nội bộ', 'Success', 'B004', NULL, 'ST012', '2024-01-12 10:15:00'),
  ('TRX013', 4, 'ACC017', 'ACC018', 1500000, 12000000, 10500000, 'Chuyển tiền khác chi nhánh', 'Success', 'B004', 'B005', 'ST012', '2024-01-13 09:00:00'),
  ('TRX014', 1, 'ACC018', NULL, 4000000, 65000000, 69000000, 'Gửi tiền mặt', 'Success', 'B005', NULL, 'ST015', '2024-01-13 10:30:00'),
  ('TRX015', 2, 'ACC019', NULL, 5000000, 95000000, 90000000, 'Rút tiền mặt', 'Success', 'B005', NULL, 'ST015', '2024-01-14 11:00:00'),
  ('TRX016', 5, 'ACC020', NULL, 75000, 40000000, 39925000, 'Phí dịch vụ hàng tháng', 'Success', 'B006', NULL, 'ST018', '2024-01-15 08:00:00'),
  ('TRX017', 4, 'ACC021', 'ACC016', 2500000, 18000000, 15500000, 'Chuyển tiền khác chi nhánh', 'Success', 'B006', 'B004', 'ST018', '2024-01-16 09:15:00'),
  ('TRX018', 3, 'ACC022', 'ACC023', 3000000, 72000000, 69000000, 'Chuyển tiền nội bộ', 'Success', 'B004', NULL, 'ST013', '2024-01-16 14:00:00'),
  ('TRX019', 2, 'ACC024', NULL, 8000000, 110000000, 102000000, 'Rút tiền mặt lớn', 'Success', 'B006', NULL, 'ST019', '2024-01-17 10:30:00'),
  ('TRX020', 1, 'ACC025', NULL, 6000000, 9000000, 15000000, 'Gửi tiền lương', 'Success', 'B004', NULL, 'ST012', '2024-01-18 09:00:00');

-- ============================================================
-- 8. CREATE INDEXES FOR PERFORMANCE
-- ============================================================

CREATE INDEX idx_transactions_created ON transactions(CreatedAt);
CREATE INDEX idx_accounts_branch_customer ON accounts(BranchID, CustomerID);
CREATE INDEX idx_customers_branch ON customers(BranchID);
CREATE INDEX idx_transactions_amount ON transactions(Amount);

COMMIT;

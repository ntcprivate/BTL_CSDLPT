"""
Pydantic schemas cho hệ thống ngân hàng phân tán Hub-Spoke.
Các model phản ánh đúng schema SQL trong init-scripts/.
"""

from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Optional

from pydantic import BaseModel, EmailStr, Field


# ── Enums ─────────────────────────────────────────────────────────────────────

class Gender(str, Enum):
    MALE = "M"
    FEMALE = "F"


class AccountType(str, Enum):
    SAVINGS = "Savings"
    CHECKING = "Checking"
    INVESTMENT = "Investment"


class AccountStatus(str, Enum):
    ACTIVE = "Active"
    CLOSED = "Closed"
    SUSPENDED = "Suspended"


class TransactionStatus(str, Enum):
    PENDING = "Pending"
    SUCCESS = "Success"
    FAILED = "Failed"
    CANCELED = "Canceled"


class TransactionType(str, Enum):
    DEPOSIT = "Deposit"
    WITHDRAWAL = "Withdrawal"
    TRANSFER_INTERNAL = "Transfer_Internal"
    TRANSFER_INTER_BRANCH = "Transfer_InterBranch"
    FEE = "Fee"
    INTEREST = "Interest"


class Region(str, Enum):
    HN = "HN"   # Spoke 1 – Miền Bắc
    DN = "DN"   # Spoke 2 – Miền Trung
    HCM = "HCM" # Spoke 3 – Miền Nam


# ── Branch ────────────────────────────────────────────────────────────────────

class BranchBase(BaseModel):
    BranchID: str = Field(..., max_length=10)
    BranchName: str = Field(..., max_length=100)
    Address: Optional[str] = Field(None, max_length=200)
    PhoneNumber: Optional[str] = Field(None, max_length=15)
    Province: str = Field(..., max_length=100)


class Branch(BranchBase):
    CreatedAt: Optional[datetime] = None
    UpdatedAt: Optional[datetime] = None

    class Config:
        from_attributes = True


# ── Customer ──────────────────────────────────────────────────────────────────

class CustomerCreate(BaseModel):
    """Body để tạo khách hàng mới. BranchID quyết định routing sang spoke nào."""
    CustomerID: Optional[str] = Field(None, max_length=10)
    FullName: str = Field(..., max_length=100)
    BirthDate: Optional[date] = None
    Gender: Optional[str] = Field(None, pattern="^(M|F)$")
    Address: Optional[str] = Field(None, max_length=200)
    PhoneNumber: Optional[str] = Field(None, max_length=15)
    IdentityNumber: Optional[str] = Field(None, max_length=20)
    Email: Optional[str] = Field(None, max_length=100)
    BranchID: str = Field(..., max_length=10)


class Customer(CustomerCreate):
    CreatedAt: Optional[datetime] = None
    UpdatedAt: Optional[datetime] = None

    class Config:
        from_attributes = True


# ── Account ───────────────────────────────────────────────────────────────────

class AccountCreate(BaseModel):
    """Body để mở tài khoản mới. BranchID quyết định routing sang spoke nào."""
    AccountID: Optional[str] = Field(None, max_length=10)
    AccountNumber: str = Field(..., max_length=20)
    CustomerID: str = Field(..., max_length=10)
    BranchID: str = Field(..., max_length=10)
    AccountType: AccountType = AccountType.SAVINGS
    OpenDate: date
    Balance: Decimal = Field(default=Decimal("0"), ge=0)
    Status: AccountStatus = AccountStatus.ACTIVE


class Account(AccountCreate):
    CreatedAt: Optional[datetime] = None
    UpdatedAt: Optional[datetime] = None

    class Config:
        from_attributes = True


# ── Staff ─────────────────────────────────────────────────────────────────────

class StaffCreate(BaseModel):
    """Body để tạo nhân viên mới."""
    StaffID: str = Field(..., max_length=10)
    FullName: str = Field(..., max_length=100)
    BirthDate: Optional[date] = None
    PhoneNumber: Optional[str] = Field(None, max_length=15)
    BranchID: str = Field(..., max_length=10)
    Position: Optional[str] = Field(None, max_length=50)
    Role: Optional[str] = Field(None, max_length=50)


class Staff(StaffCreate):
    CreatedAt: Optional[datetime] = None
    UpdatedAt: Optional[datetime] = None

    class Config:
        from_attributes = True


# ── Transaction ───────────────────────────────────────────────────────────────

class Transaction(BaseModel):
    """Giao dịch trả về từ database."""
    TransactionID: str
    TypeID: Optional[int] = None
    SourceAccountID: Optional[str] = None
    TargetAccountID: Optional[str] = None
    Amount: Decimal
    BeforeBalance: Optional[Decimal] = None
    AfterBalance: Optional[Decimal] = None
    Description: Optional[str] = None
    Status: TransactionStatus = TransactionStatus.PENDING
    SourceBranchID: str
    TargetBranchID: Optional[str] = None
    StaffID: Optional[str] = None
    TransactionTime: Optional[datetime] = None
    CreatedAt: Optional[datetime] = None
    UpdatedAt: Optional[datetime] = None

    class Config:
        from_attributes = True


# ── Request bodies cho Transaction endpoints ──────────────────────────────────

class DepositRequest(BaseModel):
    """Yêu cầu gửi tiền vào tài khoản."""
    account_id: str = Field(..., description="AccountID cần gửi tiền")
    region: Region = Field(..., description="Region của tài khoản (HN/DN/HCM)")
    amount: Decimal = Field(..., gt=0, description="Số tiền gửi (> 0)")
    description: Optional[str] = Field("Gửi tiền mặt", max_length=200)
    staff_id: Optional[str] = Field(None, max_length=10)


class WithdrawRequest(BaseModel):
    """Yêu cầu rút tiền từ tài khoản."""
    account_id: str = Field(..., description="AccountID cần rút tiền")
    region: Region = Field(..., description="Region của tài khoản (HN/DN/HCM)")
    amount: Decimal = Field(..., gt=0, description="Số tiền rút (> 0)")
    description: Optional[str] = Field("Rút tiền mặt", max_length=200)
    staff_id: Optional[str] = Field(None, max_length=10)


class TransferRequest(BaseModel):
    """Chuyển tiền cùng chi nhánh (2 tài khoản cùng region)."""
    source_account_id: str = Field(..., description="AccountID nguồn")
    target_account_id: str = Field(..., description="AccountID đích")
    region: Region = Field(..., description="Region chung của cả 2 tài khoản")
    amount: Decimal = Field(..., gt=0)
    description: Optional[str] = Field("Chuyển tiền nội bộ", max_length=200)
    staff_id: Optional[str] = Field(None, max_length=10)
    simulate_lock_seconds: int = Field(
        0,
        ge=0,
        le=30,
        description="Demo only: hold account locks for N seconds before writing",
    )


class TransferCrossRequest(BaseModel):
    """Chuyển tiền khác chi nhánh – sử dụng 2PC."""
    source_account_id: str = Field(..., description="AccountID nguồn")
    source_region: Region = Field(..., description="Region của tài khoản nguồn")
    target_account_id: str = Field(..., description="AccountID đích")
    target_region: Region = Field(..., description="Region của tài khoản đích")
    amount: Decimal = Field(..., gt=0)
    description: Optional[str] = Field("Chuyển tiền khác chi nhánh", max_length=200)
    staff_id: Optional[str] = Field(None, max_length=10)
    simulate_lock_seconds: int = Field(
        0,
        ge=0,
        le=30,
        description="Demo only: hold account locks for N seconds before XA prepare",
    )

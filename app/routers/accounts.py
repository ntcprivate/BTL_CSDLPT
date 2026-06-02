"""
Router: /accounts
Quản lý tài khoản ngân hàng trên hệ thống phân tán Hub-Spoke.

- Hub UNION view `all_accounts` → dùng để list toàn hệ thống.
- Spoke lưu bản ghi gốc → dùng để đọc chi tiết / mở tài khoản mới.
"""

import logging
from decimal import Decimal
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query

from db import get_hub_connection, get_spoke_connection
from app.models.schemas import Account, AccountCreate

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/accounts", tags=["accounts"])

VALID_REGIONS = {"HN", "DN", "HCM"}


def _validate_region(region: str) -> str:
    r = region.upper()
    if r not in VALID_REGIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Region không hợp lệ: '{region}'. Phải là một trong {sorted(VALID_REGIONS)}",
        )
    return r


def _branch_to_region(branch_id: str) -> str:
    """Suy ra region từ BranchID theo sharding rules."""
    b = branch_id.upper()
    if b.startswith("B") and len(b) >= 2 and b[1:].isdigit():
        digit = int(b[1:])
        if 1 <= digit <= 3:
            return "HN"
        elif 4 <= digit <= 6:
            return "DN"
        elif 7 <= digit <= 9:
            return "HCM"
    raise HTTPException(
        status_code=400,
        detail=f"Không xác định được region từ BranchID: {branch_id}",
    )


# ── GET / ─────────────────────────────────────────────────────────────────────

def _generate_next_account_id() -> str:
    conn = None
    try:
        conn = get_hub_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT COALESCE(MAX(CAST(SUBSTRING(AccountID, 4) AS UNSIGNED)), 0) + 1 AS next_num
            FROM all_accounts
            WHERE AccountID REGEXP '^ACC[0-9]+$'
            """
        )
        row = cursor.fetchone()
        cursor.close()
        next_num = int(row["next_num"] if row else 1)
        return f"ACC{next_num:03d}"
    finally:
        if conn:
            conn.close()


@router.get("/", response_model=List[dict], summary="Danh sách tài khoản")
def list_accounts(
    branch_id: Optional[str] = Query(None, description="Lọc theo BranchID"),
    customer_id: Optional[str] = Query(None, description="Lọc theo CustomerID"),
    status: Optional[str] = Query(None, description="Lọc theo Status (Active/Closed/Suspended)"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    """
    Lấy danh sách tài khoản từ Hub UNION view `all_accounts`.
    Hỗ trợ lọc theo branch_id, customer_id, status.
    """
    conn = None
    try:
        conn = get_hub_connection()
        cursor = conn.cursor(dictionary=True)

        conditions = []
        params: list = []

        if branch_id:
            conditions.append("BranchID = %s")
            params.append(branch_id)
        if customer_id:
            conditions.append("CustomerID = %s")
            params.append(customer_id)
        if status:
            conditions.append("Status = %s")
            params.append(status)

        where_clause = ("WHERE " + " AND ".join(conditions)) if conditions else ""
        sql = f"SELECT * FROM all_accounts {where_clause} LIMIT %s OFFSET %s"
        params += [limit, offset]

        cursor.execute(sql, params)
        rows = cursor.fetchall()
        cursor.close()
        return rows
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("list_accounts error: %s", exc)
        raise HTTPException(status_code=503, detail=f"Lỗi kết nối database: {exc}")
    finally:
        if conn:
            conn.close()


# ── GET /{id} ─────────────────────────────────────────────────────────────────

@router.get("/lookup/{account_id}", response_model=dict, summary="Tra cứu tài khoản toàn hệ thống")
def lookup_account(account_id: str):
    """
    Tra cứu tài khoản từ Hub theo AccountID, không cần truyền region.
    Trả về thông tin chủ tài khoản, chi nhánh và region suy ra từ BranchID.
    """
    conn = None
    try:
        conn = get_hub_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT
                a.AccountID,
                a.AccountNumber,
                a.CustomerID,
                c.FullName AS CustomerName,
                a.BranchID,
                b.BranchName,
                b.Province,
                a.Balance,
                a.Status
            FROM all_accounts a
            LEFT JOIN all_customers c ON c.CustomerID = a.CustomerID
            LEFT JOIN (
                SELECT
                    BranchID,
                    MIN(BranchName) AS BranchName,
                    MIN(Province) AS Province
                FROM all_branches
                GROUP BY BranchID
            ) b ON b.BranchID = a.BranchID
            WHERE a.AccountID = %s
            LIMIT 1
            """,
            (account_id,),
        )
        row = cursor.fetchone()
        cursor.close()
        if not row:
            raise HTTPException(status_code=404, detail="Tài khoản không tồn tại")
        return {
            **row,
            "region": _branch_to_region(row["BranchID"]),
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("lookup_account error: %s", exc)
        raise HTTPException(status_code=503, detail=f"Lỗi kết nối database: {exc}")
    finally:
        if conn:
            conn.close()


@router.get("/{account_id}", response_model=dict, summary="Chi tiết tài khoản")
def get_account(
    account_id: str,
    region: str = Query(..., description="Region của tài khoản (HN/DN/HCM)"),
):
    """
    Lấy chi tiết tài khoản từ đúng Spoke.
    Cần truyền `region` để xác định spoke cần kết nối.
    """
    region = _validate_region(region)
    conn = None
    try:
        conn = get_spoke_connection(region)
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT * FROM accounts WHERE AccountID = %s", (account_id,)
        )
        row = cursor.fetchone()
        cursor.close()
        if not row:
            raise HTTPException(status_code=404, detail=f"Không tìm thấy tài khoản {account_id}")
        return row
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("get_account error: %s", exc)
        raise HTTPException(status_code=503, detail=f"Lỗi kết nối database: {exc}")
    finally:
        if conn:
            conn.close()


# ── POST / ────────────────────────────────────────────────────────────────────

@router.post("/", response_model=dict, status_code=201, summary="Mở tài khoản mới")
def create_account(body: AccountCreate):
    """
    Mở tài khoản mới trên đúng Spoke, routing dựa theo BranchID.

    Mapping BranchID → Region:
    - B01-B03 → HN, B04-B06 → DN, B07-B09 → HCM
    """
    region = _branch_to_region(body.BranchID)
    account_id = _generate_next_account_id()
    conn = None
    try:
        conn = get_spoke_connection(region)
        cursor = conn.cursor()
        sql = """
            INSERT INTO accounts
                (AccountID, AccountNumber, CustomerID, BranchID,
                 AccountType, OpenDate, Balance, Status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """
        cursor.execute(
            sql,
            (
                account_id,
                body.AccountNumber,
                body.CustomerID,
                body.BranchID,
                body.AccountType.value,
                body.OpenDate,
                float(body.Balance),
                body.Status.value,
            ),
        )
        conn.commit()
        cursor.close()
        return {
            "message": "Mở tài khoản thành công",
            "AccountID": account_id,
            "region": region,
        }
    except HTTPException:
        raise
    except Exception as exc:
        if conn:
            conn.rollback()
        logger.error("create_account error: %s", exc)
        raise HTTPException(status_code=503, detail=f"Lỗi kết nối database: {exc}")
    finally:
        if conn:
            conn.close()

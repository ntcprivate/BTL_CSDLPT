"""
Router: /customers
Quản lý khách hàng trên hệ thống ngân hàng phân tán Hub-Spoke.

- Hub lưu FEDERATED views (all_customers) → dùng để list / filter toàn hệ thống.
- Mỗi Spoke lưu bản ghi gốc → dùng để đọc chi tiết / tạo mới.
"""

import logging
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query

from db import get_hub_connection, get_spoke_connection
from app.models.schemas import Customer, CustomerCreate, Region

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/customers", tags=["customers"])

VALID_REGIONS = {"HN", "DN", "HCM"}


def _generate_customer_id() -> str:
    """
    Sinh CustomerID global tiếp theo dựa trên hub view all_customers.
    Format: CUS001, CUS002, ...
    """
    conn = None
    try:
        conn = get_hub_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT MAX(CAST(SUBSTRING(CustomerID, 4) AS UNSIGNED)) AS max_id
            FROM all_customers
            WHERE CustomerID REGEXP '^CUS[0-9]+$'
            """
        )
        row = cursor.fetchone()
        cursor.close()
        next_id = int((row or {}).get("max_id") or 0) + 1
        return f"CUS{next_id:03d}"
    finally:
        if conn:
            conn.close()


def _validate_region(region: str) -> str:
    """Kiểm tra region hợp lệ, raise HTTP 400 nếu không."""
    r = region.upper()
    if r not in VALID_REGIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Region không hợp lệ: '{region}'. Phải là một trong {sorted(VALID_REGIONS)}",
        )
    return r


def _row_to_customer(row: dict) -> dict:
    """Chuyển dict từ cursor thành dict tương thích Customer schema."""
    return {k: v for k, v in row.items()}


# ── GET / ─────────────────────────────────────────────────────────────────────

@router.get("/", response_model=List[dict], summary="Danh sách khách hàng")
def list_customers(
    branch_id: Optional[str] = Query(None, description="Lọc theo BranchID"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    """
    Lấy danh sách khách hàng từ Hub (UNION view `all_customers`).
    Tuỳ chọn lọc theo `branch_id`.
    """
    conn = None
    try:
        conn = get_hub_connection()
        cursor = conn.cursor(dictionary=True)

        if branch_id:
            sql = (
                "SELECT * FROM all_customers WHERE BranchID = %s "
                "LIMIT %s OFFSET %s"
            )
            cursor.execute(sql, (branch_id, limit, offset))
        else:
            sql = "SELECT * FROM all_customers LIMIT %s OFFSET %s"
            cursor.execute(sql, (limit, offset))

        rows = cursor.fetchall()
        cursor.close()
        return rows
    except Exception as exc:
        logger.error("list_customers error: %s", exc)
        raise HTTPException(status_code=503, detail=f"Lỗi kết nối database: {exc}")
    finally:
        if conn:
            conn.close()


# ── GET /{id} ─────────────────────────────────────────────────────────────────

@router.get("/{customer_id}", response_model=dict, summary="Chi tiết khách hàng")
def get_customer(
    customer_id: str,
    region: str = Query(..., description="Region spoke (HN/DN/HCM)"),
):
    """
    Lấy chi tiết khách hàng từ đúng Spoke.
    Cần `region` để xác định kết nối spoke nào.
    """
    region = _validate_region(region)
    conn = None
    try:
        conn = get_spoke_connection(region)
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT * FROM customers WHERE CustomerID = %s", (customer_id,)
        )
        row = cursor.fetchone()
        cursor.close()
        if not row:
            raise HTTPException(status_code=404, detail=f"Không tìm thấy khách hàng {customer_id}")
        return row
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("get_customer error: %s", exc)
        raise HTTPException(status_code=503, detail=f"Lỗi kết nối database: {exc}")
    finally:
        if conn:
            conn.close()


# ── POST / ────────────────────────────────────────────────────────────────────

@router.post("/", response_model=dict, status_code=201, summary="Tạo khách hàng mới")
def create_customer(body: CustomerCreate):
    """
    Tạo khách hàng mới trên đúng Spoke dựa theo prefix BranchID.

    - B01-B03 → HN (Spoke 1)
    - B04-B06 → DN (Spoke 2)
    - B07-B09 → HCM (Spoke 3)

    Nếu BranchID không xác định được region, trả HTTP 400.
    """
    branch = body.BranchID.upper()
    customer_id = body.CustomerID.strip() if body.CustomerID else _generate_customer_id()
    # Mapping theo sharding rules trong hub_init.sql
    if branch.startswith("B") and len(branch) >= 2 and branch[1:].isdigit():
        digit = int(branch[1:])
        if 1 <= digit <= 3:
            region = "HN"
        elif 4 <= digit <= 6:
            region = "DN"
        elif 7 <= digit <= 9:
            region = "HCM"
        else:
            raise HTTPException(status_code=400, detail=f"Không xác định được region từ BranchID: {body.BranchID}")
    else:
        raise HTTPException(status_code=400, detail=f"BranchID không hợp lệ: {body.BranchID}")

    conn = None
    try:
        conn = get_spoke_connection(region)
        cursor = conn.cursor()
        sql = """
            INSERT INTO customers
                (CustomerID, FullName, BirthDate, Gender, Address, PhoneNumber,
                 IdentityNumber, Email, BranchID)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """
        cursor.execute(
            sql,
            (
                customer_id,
                body.FullName,
                body.BirthDate,
                body.Gender,
                body.Address,
                body.PhoneNumber,
                body.IdentityNumber,
                body.Email,
                body.BranchID,
            ),
        )
        conn.commit()
        cursor.close()
        return {"message": "Tạo khách hàng thành công", "CustomerID": customer_id, "region": region}
    except HTTPException:
        raise
    except Exception as exc:
        if conn:
            conn.rollback()
        logger.error("create_customer error: %s", exc)
        raise HTTPException(status_code=503, detail=f"Lỗi kết nối database: {exc}")
    finally:
        if conn:
            conn.close()

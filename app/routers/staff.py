"""
Router: /staff
Quản lý nhân viên ngân hàng trên hệ thống phân tán.

- Hub UNION view `all_staff` → lấy danh sách toàn hệ thống.
- Spoke lưu bản ghi gốc → thêm nhân viên mới đúng chi nhánh.
"""

import logging
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query

from db import get_hub_connection, get_spoke_connection
from app.models.schemas import Staff, StaffCreate

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/staff", tags=["staff"])

VALID_REGIONS = {"HN", "DN", "HCM"}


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

@router.get("/", response_model=List[dict], summary="Danh sách nhân viên")
def list_staff(
    branch_id: Optional[str] = Query(None, description="Lọc theo BranchID"),
    role: Optional[str] = Query(None, description="Lọc theo Role (Manager/Teller/Officer)"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    """
    Lấy danh sách nhân viên từ Hub UNION view `all_staff`.
    Hỗ trợ lọc theo branch_id và role.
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
        if role:
            conditions.append("Role = %s")
            params.append(role)

        where_clause = ("WHERE " + " AND ".join(conditions)) if conditions else ""
        sql = f"SELECT * FROM all_staff {where_clause} LIMIT %s OFFSET %s"
        params += [limit, offset]

        cursor.execute(sql, params)
        rows = cursor.fetchall()
        cursor.close()
        return rows
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("list_staff error: %s", exc)
        raise HTTPException(status_code=503, detail=f"Lỗi kết nối database: {exc}")
    finally:
        if conn:
            conn.close()


# ── POST / ────────────────────────────────────────────────────────────────────

@router.post("/", response_model=dict, status_code=201, summary="Thêm nhân viên mới")
def create_staff(body: StaffCreate):
    """
    Thêm nhân viên mới vào đúng Spoke, routing dựa theo BranchID.

    Mapping BranchID → Region:
    - B01-B03 → HN, B04-B06 → DN, B07-B09 → HCM
    """
    region = _branch_to_region(body.BranchID)
    conn = None
    try:
        conn = get_spoke_connection(region)
        cursor = conn.cursor()
        sql = """
            INSERT INTO staff
                (StaffID, FullName, BirthDate, PhoneNumber, BranchID, Position, Role)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """
        cursor.execute(
            sql,
            (
                body.StaffID,
                body.FullName,
                body.BirthDate,
                body.PhoneNumber,
                body.BranchID,
                body.Position,
                body.Role,
            ),
        )
        conn.commit()
        cursor.close()
        return {
            "message": "Thêm nhân viên thành công",
            "StaffID": body.StaffID,
            "region": region,
        }
    except HTTPException:
        raise
    except Exception as exc:
        if conn:
            conn.rollback()
        logger.error("create_staff error: %s", exc)
        raise HTTPException(status_code=503, detail=f"Lỗi kết nối database: {exc}")
    finally:
        if conn:
            conn.close()

"""
Router: /reports
Báo cáo tổng hợp toàn hệ thống, query từ Hub database.

- Hub UNION views tổng hợp dữ liệu từ tất cả 3 Spoke qua FEDERATED tables.
- Các endpoint đây đều read-only, không modify dữ liệu.
"""

import logging
from typing import List

from fastapi import APIRouter, HTTPException, Query

from db import get_hub_connection

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/reports", tags=["reports"])


def _ensure_distributed_log_table(cursor) -> None:
    cursor.execute(
        """CREATE TABLE IF NOT EXISTS distributed_transaction_log (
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
           ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci"""
    )
    cursor.execute(
        "ALTER TABLE distributed_transaction_log "
        "MODIFY status ENUM('Preparing', 'Prepared', 'CommitPending', 'Committed', 'RolledBack', 'Failed') NOT NULL"
    )
    cursor.execute(
        """SELECT COLUMN_NAME
           FROM INFORMATION_SCHEMA.COLUMNS
           WHERE TABLE_SCHEMA = DATABASE()
             AND TABLE_NAME = 'distributed_transaction_log'"""
    )
    columns = {row[0] if not isinstance(row, dict) else row["COLUMN_NAME"] for row in cursor.fetchall()}
    additions = {
        "source_xa_id": "ALTER TABLE distributed_transaction_log ADD COLUMN source_xa_id VARCHAR(80)",
        "target_xa_id": "ALTER TABLE distributed_transaction_log ADD COLUMN target_xa_id VARCHAR(80)",
        "source_prepared": "ALTER TABLE distributed_transaction_log ADD COLUMN source_prepared BOOLEAN NOT NULL DEFAULT FALSE",
        "target_prepared": "ALTER TABLE distributed_transaction_log ADD COLUMN target_prepared BOOLEAN NOT NULL DEFAULT FALSE",
        "source_committed": "ALTER TABLE distributed_transaction_log ADD COLUMN source_committed BOOLEAN NOT NULL DEFAULT FALSE",
        "target_committed": "ALTER TABLE distributed_transaction_log ADD COLUMN target_committed BOOLEAN NOT NULL DEFAULT FALSE",
        "updated_at": "ALTER TABLE distributed_transaction_log ADD COLUMN updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP",
    }
    for column, statement in additions.items():
        if column not in columns:
            cursor.execute(statement)


# ── GET /total-balance ────────────────────────────────────────────────────────

@router.get("/total-balance", response_model=dict, summary="Tổng số dư toàn hệ thống")
def total_balance():
    """
    Tổng số dư toàn hệ thống, phân tách theo từng chi nhánh.
    Query từ Hub UNION view `all_accounts` (bao gồm 3 Spoke qua FEDERATED).
    """
    conn = None
    try:
        conn = get_hub_connection()
        cursor = conn.cursor(dictionary=True)

        # Tổng toàn hệ thống
        cursor.execute(
            "SELECT COUNT(*) AS total_accounts, SUM(Balance) AS total_balance "
            "FROM all_accounts WHERE Status = 'Active'"
        )
        summary = cursor.fetchone()

        # Phân tách theo chi nhánh
        cursor.execute(
            """SELECT BranchID,
                      COUNT(*) AS num_accounts,
                      SUM(Balance) AS branch_balance
               FROM all_accounts
               WHERE Status = 'Active'
               GROUP BY BranchID
               ORDER BY branch_balance DESC"""
        )
        by_branch = cursor.fetchall()
        cursor.close()

        return {
            "total_accounts": summary["total_accounts"] if summary else 0,
            "total_balance": float(summary["total_balance"] or 0) if summary else 0.0,
            "by_branch": [
                {
                    "BranchID": r["BranchID"],
                    "num_accounts": r["num_accounts"],
                    "branch_balance": float(r["branch_balance"] or 0),
                }
                for r in by_branch
            ],
        }
    except Exception as exc:
        logger.error("total_balance error: %s", exc)
        raise HTTPException(status_code=503, detail=f"Lỗi kết nối database: {exc}")
    finally:
        if conn:
            conn.close()


# ── GET /top-customers ────────────────────────────────────────────────────────

@router.get("/top-customers", response_model=List[dict], summary="Top khách hàng số dư cao nhất")
def top_customers(limit: int = Query(10, ge=1, le=100, description="Số lượng top KH")):
    """
    Lấy danh sách top khách hàng có tổng số dư lớn nhất toàn hệ thống.
    JOIN `all_accounts` và `all_customers` trên Hub.
    """
    conn = None
    try:
        conn = get_hub_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """SELECT
                   c.CustomerID,
                   c.FullName,
                   c.Email,
                   c.BranchID,
                   COUNT(a.AccountID) AS num_accounts,
                   SUM(a.Balance) AS total_balance
               FROM all_accounts a
               JOIN (
                   SELECT CustomerID,
                          MIN(FullName) AS FullName,
                          MIN(Email) AS Email,
                          MIN(BranchID) AS BranchID
                   FROM all_customers
                   GROUP BY CustomerID
               ) c ON a.CustomerID = c.CustomerID
               WHERE a.Status = 'Active'
               GROUP BY c.CustomerID, c.FullName, c.Email, c.BranchID
               ORDER BY total_balance DESC
               LIMIT %s""",
            (limit,),
        )
        rows = cursor.fetchall()
        cursor.close()
        return [
            {
                **r,
                "total_balance": float(r["total_balance"] or 0),
            }
            for r in rows
        ]
    except Exception as exc:
        logger.error("top_customers error: %s", exc)
        raise HTTPException(status_code=503, detail=f"Lỗi kết nối database: {exc}")
    finally:
        if conn:
            conn.close()


# ── GET /cross-transfers ──────────────────────────────────────────────────────

@router.get("/cross-transfers", response_model=List[dict], summary="Giao dịch liên chi nhánh")
def cross_transfers(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    """
    Danh sách giao dịch liên chi nhánh (TargetBranchID IS NOT NULL và khác SourceBranchID).
    Query từ Hub UNION view `all_transactions` (tổng hợp qua FEDERATED tables từ 3 Spoke).
    TypeID = 4 tương đương Transfer_InterBranch.
    """
    conn = None
    try:
        conn = get_hub_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """SELECT
                   logical_transaction_id AS TransactionID,
                   MAX(TypeID) AS TypeID,
                   MAX(SourceAccountID) AS SourceAccountID,
                   MAX(TargetAccountID) AS TargetAccountID,
                   MAX(Amount) AS Amount,
                   MAX(CASE WHEN SourceAccountID IS NOT NULL THEN BeforeBalance END) AS SourceBeforeBalance,
                   MAX(CASE WHEN SourceAccountID IS NOT NULL THEN AfterBalance END) AS SourceAfterBalance,
                   MAX(CASE WHEN SourceAccountID IS NULL AND TargetAccountID IS NOT NULL THEN BeforeBalance END) AS TargetBeforeBalance,
                   MAX(CASE WHEN SourceAccountID IS NULL AND TargetAccountID IS NOT NULL THEN AfterBalance END) AS TargetAfterBalance,
                   MAX(Description) AS Description,
                   MAX(Status) AS Status,
                   MAX(SourceBranchID) AS SourceBranchID,
                   MAX(TargetBranchID) AS TargetBranchID,
                   MAX(StaffID) AS StaffID,
                   MIN(TransactionTime) AS TransactionTime
               FROM (
                   SELECT
                       CASE
                           WHEN TypeID = 4 AND RIGHT(TransactionID, 2) = '_T'
                           THEN LEFT(TransactionID, CHAR_LENGTH(TransactionID) - 2)
                           ELSE TransactionID
                       END AS logical_transaction_id,
                       t.*
                   FROM all_transactions t
                   WHERE TypeID = 4
                     AND TargetBranchID IS NOT NULL
                     AND SourceBranchID != TargetBranchID
               ) logical_transfers
               GROUP BY logical_transaction_id
               ORDER BY TransactionTime DESC
               LIMIT %s OFFSET %s""",
            (limit, offset),
        )
        rows = cursor.fetchall()
        cursor.close()
        return rows
    except Exception as exc:
        logger.error("cross_transfers error: %s", exc)
        raise HTTPException(status_code=503, detail=f"Lỗi kết nối database: {exc}")
    finally:
        if conn:
            conn.close()


# ── GET /multi-branch-customers ───────────────────────────────────────────────

@router.get("/multi-branch-customers", response_model=List[dict], summary="KH có tài khoản ở nhiều chi nhánh")
def multi_branch_customers():
    """
    Tìm khách hàng có tài khoản ở nhiều chi nhánh khác nhau.
    JOIN all_accounts + all_customers trên Hub, đếm số BranchID distinct.
    """
    conn = None
    try:
        conn = get_hub_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """SELECT
                   c.CustomerID,
                   c.FullName,
                   c.Email,
                   c.BranchID AS HomeBranch,
                   COUNT(DISTINCT a.BranchID) AS num_branches,
                   GROUP_CONCAT(DISTINCT a.BranchID ORDER BY a.BranchID) AS branch_list,
                   COUNT(a.AccountID) AS num_accounts,
                   SUM(a.Balance) AS total_balance
               FROM all_accounts a
               JOIN (
                   SELECT CustomerID,
                          MIN(FullName) AS FullName,
                          MIN(Email) AS Email,
                          MIN(BranchID) AS BranchID
                   FROM all_customers
                   GROUP BY CustomerID
               ) c ON a.CustomerID = c.CustomerID
               WHERE a.Status = 'Active'
               GROUP BY c.CustomerID, c.FullName, c.Email, c.BranchID
               HAVING num_branches > 1
               ORDER BY num_branches DESC, total_balance DESC"""
        )
        rows = cursor.fetchall()
        cursor.close()
        return [
            {
                **r,
                "total_balance": float(r["total_balance"] or 0),
            }
            for r in rows
        ]
    except Exception as exc:
        logger.error("multi_branch_customers error: %s", exc)
        raise HTTPException(status_code=503, detail=f"Lỗi kết nối database: {exc}")
    finally:
        if conn:
            conn.close()


# ── GET /transaction-stats ────────────────────────────────────────────────────

@router.get("/transaction-stats", response_model=List[dict], summary="Thống kê giao dịch theo thời gian")
def transaction_stats(
    group_by: str = Query("day", description="Nhóm theo: day, month, year"),
):
    """
    Báo cáo số lượng giao dịch theo thời gian trên toàn hệ thống.
    Query từ Hub UNION view `all_transactions`.
    """
    format_map = {
        "day": "%Y-%m-%d",
        "month": "%Y-%m",
        "year": "%Y",
    }
    fmt = format_map.get(group_by, "%Y-%m-%d")

    conn = None
    try:
        conn = get_hub_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            f"""SELECT
                   DATE_FORMAT(TransactionTime, %s) AS period,
                   COUNT(*) AS total_transactions,
                   SUM(Amount) AS total_amount,
                   SUM(CASE WHEN TypeID = 1 THEN 1 ELSE 0 END) AS deposits,
                   SUM(CASE WHEN TypeID = 2 THEN 1 ELSE 0 END) AS withdrawals,
                   SUM(CASE WHEN TypeID = 3 THEN 1 ELSE 0 END) AS internal_transfers,
                   SUM(CASE WHEN TypeID = 4 THEN 1 ELSE 0 END) AS cross_transfers
               FROM (
                   SELECT
                       logical_transaction_id,
                       MIN(TransactionTime) AS TransactionTime,
                       MAX(TypeID) AS TypeID,
                       MAX(Amount) AS Amount,
                       MAX(Status) AS Status
                   FROM (
                       SELECT
                           CASE
                               WHEN TypeID = 4 AND RIGHT(TransactionID, 2) = '_T'
                               THEN LEFT(TransactionID, CHAR_LENGTH(TransactionID) - 2)
                               ELSE TransactionID
                           END AS logical_transaction_id,
                           t.*
                       FROM all_transactions t
                   ) normalized_transactions
                   WHERE Status = 'Success'
                   GROUP BY logical_transaction_id
               ) logical_transactions
               WHERE Status = 'Success'
               GROUP BY period
               ORDER BY period""",
            (fmt,),
        )
        rows = cursor.fetchall()
        cursor.close()
        return [
            {
                **r,
                "total_amount": float(r["total_amount"] or 0),
            }
            for r in rows
        ]
    except Exception as exc:
        logger.error("transaction_stats error: %s", exc)
        raise HTTPException(status_code=503, detail=f"Lỗi kết nối database: {exc}")
    finally:
        if conn:
            conn.close()


# ── GET /summary ──────────────────────────────────────────────────────────────

@router.get("/summary", response_model=dict, summary="Tổng quan hệ thống")
def system_summary():
    """
    Tổng quan nhanh: tổng KH, tổng tài khoản, tổng số dư, tổng giao dịch.
    Dùng cho Dashboard.
    """
    conn = None
    try:
        conn = get_hub_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT COUNT(*) AS total FROM all_customers")
        total_customers = cursor.fetchone()["total"]

        cursor.execute(
            "SELECT COUNT(*) AS total, SUM(Balance) AS total_balance "
            "FROM all_accounts WHERE Status = 'Active'"
        )
        acc_row = cursor.fetchone()

        cursor.execute("SELECT COUNT(*) AS total FROM all_transactions")
        total_transactions = cursor.fetchone()["total"]

        cursor.close()
        return {
            "total_customers": total_customers,
            "total_accounts": acc_row["total"] if acc_row else 0,
            "total_balance": float(acc_row["total_balance"] or 0) if acc_row else 0.0,
            "total_transactions": total_transactions,
        }
    except Exception as exc:
        logger.error("system_summary error: %s", exc)
        raise HTTPException(status_code=503, detail=f"Lỗi kết nối database: {exc}")
    finally:
        if conn:
            conn.close()


@router.get("/distributed-transaction-log", response_model=List[dict], summary="Log giao dich 2PC")
def distributed_transaction_log(
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    conn = None
    try:
        conn = get_hub_connection()
        cursor = conn.cursor(dictionary=True)
        _ensure_distributed_log_table(cursor)
        cursor.execute(
            """SELECT *
               FROM distributed_transaction_log
               ORDER BY created_at DESC
               LIMIT %s OFFSET %s""",
            (limit, offset),
        )
        rows = cursor.fetchall()
        cursor.close()
        return [{**row, "amount": float(row["amount"] or 0)} for row in rows]
    except Exception as exc:
        logger.error("distributed_transaction_log error: %s", exc)
        raise HTTPException(status_code=503, detail=f"Loi ket noi database: {exc}")
    finally:
        if conn:
            conn.close()

"""
Router: /transactions
Xử lý các giao dịch ngân hàng: gửi tiền, rút tiền, chuyển tiền.

2PC (Two-Phase Commit) được áp dụng cho chuyển tiền khác chi nhánh:
  - Phase 1 (Prepare): XA START → trừ tiền nguồn + ghi transaction trên cả 2 spoke.
  - Phase 2 (Commit/Rollback): XA COMMIT hoặc XA ROLLBACK.
"""

import logging
import time
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, List, Optional

from fastapi import APIRouter, HTTPException, Query
from mysql.connector import Error as MySQLError

from db import get_hub_connection, get_spoke_connection
from app.models.schemas import (
    DepositRequest,
    WithdrawRequest,
    TransferRequest,
    TransferCrossRequest,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/transactions", tags=["transactions"])

VALID_REGIONS = {"HN", "DN", "HCM"}
LOCK_WAIT_TIMEOUT_SECONDS = 5
LOCK_CONFLICT_ERRNOS = {1205, 1213}

# TypeID theo transaction_types trong spoke init scripts
_TYPE_ID = {
    "Deposit": 1,
    "Withdrawal": 2,
    "Transfer_Internal": 3,
    "Transfer_InterBranch": 4,
}


def _validate_region(region: str) -> str:
    r = region.upper() if isinstance(region, str) else str(region).upper()
    if r not in VALID_REGIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Region không hợp lệ: '{region}'. Phải là một trong {sorted(VALID_REGIONS)}",
        )
    return r


def _gen_txn_id() -> str:
    return "TRX" + uuid.uuid4().hex[:12].upper()


def _set_lock_wait_timeout(conn) -> None:
    conn.cmd_query(f"SET SESSION innodb_lock_wait_timeout = {LOCK_WAIT_TIMEOUT_SECONDS}")


def _is_lock_conflict(exc: Exception) -> bool:
    errno = getattr(exc, "errno", None)
    if isinstance(exc, MySQLError) and errno in LOCK_CONFLICT_ERRNOS:
        return True

    message = str(exc).lower()
    return "lock wait timeout" in message or "deadlock" in message


def _lock_conflict_detail() -> str:
    return (
        "Tài khoản đang bị khóa bởi giao dịch khác hoặc phát sinh deadlock; "
        "giao dịch hiện tại đã rollback, hãy thử lại."
    )


def _hold_locks_for_demo(seconds: int) -> None:
    if seconds > 0:
        time.sleep(seconds)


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


def _log_distributed_transaction(
    transaction_id: str,
    source_account_id: str,
    source_region: str,
    target_account_id: str,
    target_region: str,
    amount: Decimal,
    status: str,
    error_message: Optional[str] = None,
    source_xa_id: Optional[str] = None,
    target_xa_id: Optional[str] = None,
) -> None:
    conn = None
    try:
        conn = get_hub_connection()
        cursor = conn.cursor()
        _ensure_distributed_log_table(cursor)
        cursor.execute(
            "SELECT log_id FROM distributed_transaction_log WHERE transaction_id = %s ORDER BY log_id DESC LIMIT 1",
            (transaction_id,),
        )
        row = cursor.fetchone()
        values = (
            source_account_id,
            source_region,
            target_account_id,
            target_region,
            float(amount),
            status,
            error_message[:500] if error_message else None,
            source_xa_id,
            target_xa_id,
        )
        if row:
            log_id = row[0] if not isinstance(row, dict) else row["log_id"]
            cursor.execute(
                """UPDATE distributed_transaction_log
                   SET source_account_id = %s,
                       source_region = %s,
                       target_account_id = %s,
                       target_region = %s,
                       amount = %s,
                       status = %s,
                       error_message = %s,
                       source_xa_id = COALESCE(%s, source_xa_id),
                       target_xa_id = COALESCE(%s, target_xa_id)
                   WHERE log_id = %s""",
                values + (log_id,),
            )
        else:
            cursor.execute(
                """INSERT INTO distributed_transaction_log
                   (transaction_id, source_account_id, source_region,
                    target_account_id, target_region, amount, status, error_message,
                    source_xa_id, target_xa_id)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (
                    transaction_id,
                    source_account_id,
                    source_region,
                    target_account_id,
                    target_region,
                    float(amount),
                    status,
                    error_message[:500] if error_message else None,
                    source_xa_id,
                    target_xa_id,
                ),
            )
        conn.commit()
        cursor.close()
    except Exception as exc:
        logger.warning("distributed transaction log write failed: %s", exc)
    finally:
        if conn:
            conn.close()


def _update_distributed_transaction_state(transaction_id: str, status: str, **fields: Any) -> None:
    allowed = {
        "source_prepared",
        "target_prepared",
        "source_committed",
        "target_committed",
        "error_message",
    }
    assignments = ["status = %s"]
    values: list[Any] = [status]
    for key, value in fields.items():
        if key not in allowed or value is None:
            continue
        assignments.append(f"{key} = %s")
        values.append(value[:500] if key == "error_message" and isinstance(value, str) else value)
    values.append(transaction_id)

    conn = None
    try:
        conn = get_hub_connection()
        cursor = conn.cursor()
        _ensure_distributed_log_table(cursor)
        cursor.execute(
            f"""UPDATE distributed_transaction_log
                SET {", ".join(assignments)}
                WHERE transaction_id = %s""",
            values,
        )
        conn.commit()
        cursor.close()
    except Exception as exc:
        logger.warning("distributed transaction log update failed: %s", exc)
    finally:
        if conn:
            conn.close()


def _get_distributed_transaction(transaction_id: str) -> dict:
    conn = None
    try:
        conn = get_hub_connection()
        cursor = conn.cursor(dictionary=True)
        _ensure_distributed_log_table(cursor)
        cursor.execute(
            """SELECT *
               FROM distributed_transaction_log
               WHERE transaction_id = %s
               ORDER BY log_id DESC
               LIMIT 1""",
            (transaction_id,),
        )
        row = cursor.fetchone()
        cursor.close()
        if not row:
            raise HTTPException(status_code=404, detail=f"Không tìm thấy log 2PC {transaction_id}")
        return row
    finally:
        if conn:
            conn.close()


def _xa_rollback(conn, xa_id: str) -> bool:
    if not xa_id:
        return False
    try:
        try:
            conn.cmd_query(f"XA END '{xa_id}'")
        except Exception:
            pass
        conn.cmd_query(f"XA ROLLBACK '{xa_id}'")
        return True
    except Exception as exc:
        logger.error("XA ROLLBACK failed for %s: %s", xa_id, exc)
        return False


def _xa_commit_or_done(conn, xa_id: str) -> bool:
    if not xa_id:
        return False
    try:
        conn.cmd_query(f"XA COMMIT '{xa_id}'")
        return True
    except Exception as exc:
        message = str(exc)
        if "XAER_NOTA" in message or "1397" in message:
            # If the prepared XA is no longer present, treat it as already resolved.
            return True
        logger.error("XA COMMIT failed for %s: %s", xa_id, exc)
        return False


def _get_account(cursor, account_id: str) -> dict:
    """Lấy thông tin tài khoản, raise 404 nếu không tồn tại."""
    cursor.execute(
        "SELECT AccountID, Balance, Status, BranchID FROM accounts WHERE AccountID = %s",
        (account_id,),
    )
    row = cursor.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy tài khoản {account_id}")
    if isinstance(row, dict):
        return row
    # fallback tuple → dict
    return {"AccountID": row[0], "Balance": row[1], "Status": row[2], "BranchID": row[3]}


def _get_account_for_update(cursor, account_id: str) -> dict:
    """Read an account row and hold its write lock until transaction end."""
    cursor.execute(
        """
        SELECT AccountID, Balance, Status, BranchID
        FROM accounts
        WHERE AccountID = %s
        FOR UPDATE
        """,
        (account_id,),
    )
    row = cursor.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy tài khoản {account_id}")
    if isinstance(row, dict):
        return row
    return {"AccountID": row[0], "Balance": row[1], "Status": row[2], "BranchID": row[3]}


# ── POST /deposit ─────────────────────────────────────────────────────────────

@router.post("/deposit", response_model=dict, summary="Gửi tiền vào tài khoản")
def deposit(body: DepositRequest):
    """
    Gửi tiền vào tài khoản trên đúng Spoke.
    TypeID = 1 (Deposit). Cần truyền đúng `region` của tài khoản.
    """
    region = _validate_region(body.region.value)
    conn = None
    try:
        conn = get_spoke_connection(region)
        _set_lock_wait_timeout(conn)
        conn.start_transaction()
        cursor = conn.cursor(dictionary=True)

        acc = _get_account_for_update(cursor, body.account_id)
        if acc["Status"] != "Active":
            raise HTTPException(status_code=400, detail="Tài khoản không ở trạng thái Active")

        before_bal = Decimal(str(acc["Balance"]))
        after_bal = before_bal + body.amount
        txn_id = _gen_txn_id()
        now = datetime.now()

        cursor.execute(
            "UPDATE accounts SET Balance = %s WHERE AccountID = %s",
            (float(after_bal), body.account_id),
        )
        cursor.execute(
            """INSERT INTO transactions
               (TransactionID, TypeID, SourceAccountID, Amount, BeforeBalance, AfterBalance,
                Description, Status, SourceBranchID, StaffID, TransactionTime)
               VALUES (%s, %s, %s, %s, %s, %s, %s, 'Success', %s, %s, %s)""",
            (
                txn_id, _TYPE_ID["Deposit"], body.account_id,
                float(body.amount), float(before_bal), float(after_bal),
                body.description, acc["BranchID"], body.staff_id, now,
            ),
        )
        conn.commit()
        cursor.close()
        return {
            "TransactionID": txn_id,
            "Status": "Success",
            "BeforeBalance": float(before_bal),
            "AfterBalance": float(after_bal),
        }
    except HTTPException:
        if conn:
            conn.rollback()
        raise
    except Exception as exc:
        if conn:
            conn.rollback()
        if _is_lock_conflict(exc):
            raise HTTPException(status_code=409, detail=_lock_conflict_detail())
        logger.error("deposit error: %s", exc)
        raise HTTPException(status_code=503, detail=f"Lỗi kết nối database: {exc}")
    finally:
        if conn:
            conn.close()


# ── POST /withdraw ────────────────────────────────────────────────────────────

@router.post("/withdraw", response_model=dict, summary="Rút tiền từ tài khoản")
def withdraw(body: WithdrawRequest):
    """
    Rút tiền từ tài khoản trên đúng Spoke.
    TypeID = 2 (Withdrawal). Kiểm tra số dư trước khi rút.
    """
    region = _validate_region(body.region.value)
    conn = None
    try:
        conn = get_spoke_connection(region)
        _set_lock_wait_timeout(conn)
        conn.start_transaction()
        cursor = conn.cursor(dictionary=True)

        acc = _get_account_for_update(cursor, body.account_id)
        if acc["Status"] != "Active":
            raise HTTPException(status_code=400, detail="Tài khoản không ở trạng thái Active")

        before_bal = Decimal(str(acc["Balance"]))
        if body.amount > before_bal:
            raise HTTPException(status_code=400, detail="Số dư không đủ để rút")

        after_bal = before_bal - body.amount
        txn_id = _gen_txn_id()
        now = datetime.now()

        cursor.execute(
            "UPDATE accounts SET Balance = %s WHERE AccountID = %s",
            (float(after_bal), body.account_id),
        )
        cursor.execute(
            """INSERT INTO transactions
               (TransactionID, TypeID, SourceAccountID, Amount, BeforeBalance, AfterBalance,
                Description, Status, SourceBranchID, StaffID, TransactionTime)
               VALUES (%s, %s, %s, %s, %s, %s, %s, 'Success', %s, %s, %s)""",
            (
                txn_id, _TYPE_ID["Withdrawal"], body.account_id,
                float(body.amount), float(before_bal), float(after_bal),
                body.description, acc["BranchID"], body.staff_id, now,
            ),
        )
        conn.commit()
        cursor.close()
        return {
            "TransactionID": txn_id,
            "Status": "Success",
            "BeforeBalance": float(before_bal),
            "AfterBalance": float(after_bal),
        }
    except HTTPException:
        if conn:
            conn.rollback()
        raise
    except Exception as exc:
        if conn:
            conn.rollback()
        if _is_lock_conflict(exc):
            raise HTTPException(status_code=409, detail=_lock_conflict_detail())
        logger.error("withdraw error: %s", exc)
        raise HTTPException(status_code=503, detail=f"Lỗi kết nối database: {exc}")
    finally:
        if conn:
            conn.close()


# ── POST /transfer/same-branch ────────────────────────────────────────────────

@router.post("/transfer/same-branch", response_model=dict, summary="Chuyển tiền cùng chi nhánh")
def transfer_same_branch(body: TransferRequest):
    """
    Chuyển tiền giữa 2 tài khoản cùng region (cùng Spoke).
    TypeID = 3 (Transfer_Internal). Dùng 1 transaction duy nhất trên Spoke.
    """
    region = _validate_region(body.region.value)
    if body.source_account_id == body.target_account_id:
        raise HTTPException(status_code=400, detail="Tài khoản nguồn và đích không được trùng nhau")

    conn = None
    try:
        conn = get_spoke_connection(region)
        _set_lock_wait_timeout(conn)
        conn.start_transaction()
        cursor = conn.cursor(dictionary=True)

        locked_accounts = {}
        for account_id in sorted([body.source_account_id, body.target_account_id]):
            locked_accounts[account_id] = _get_account_for_update(cursor, account_id)

        src = locked_accounts[body.source_account_id]
        tgt = locked_accounts[body.target_account_id]

        if src["Status"] != "Active":
            raise HTTPException(status_code=400, detail="Tài khoản nguồn không Active")
        if tgt["Status"] != "Active":
            raise HTTPException(status_code=400, detail="Tài khoản đích không Active")

        src_before = Decimal(str(src["Balance"]))
        if body.amount > src_before:
            raise HTTPException(status_code=400, detail="Số dư tài khoản nguồn không đủ")

        src_after = src_before - body.amount
        tgt_before = Decimal(str(tgt["Balance"]))
        tgt_after = tgt_before + body.amount
        txn_id = _gen_txn_id()
        now = datetime.now()
        _hold_locks_for_demo(body.simulate_lock_seconds)

        cursor.execute(
            "UPDATE accounts SET Balance = %s WHERE AccountID = %s",
            (float(src_after), body.source_account_id),
        )
        cursor.execute(
            "UPDATE accounts SET Balance = %s WHERE AccountID = %s",
            (float(tgt_after), body.target_account_id),
        )
        cursor.execute(
            """INSERT INTO transactions
               (TransactionID, TypeID, SourceAccountID, TargetAccountID, Amount,
                BeforeBalance, AfterBalance, Description, Status,
                SourceBranchID, TargetBranchID, StaffID, TransactionTime)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'Success', %s, %s, %s, %s)""",
            (
                txn_id, _TYPE_ID["Transfer_Internal"],
                body.source_account_id, body.target_account_id,
                float(body.amount), float(src_before), float(src_after),
                body.description,
                src["BranchID"], tgt["BranchID"], body.staff_id, now,
            ),
        )
        conn.commit()
        cursor.close()
        return {
            "TransactionID": txn_id,
            "Status": "Success",
            "SourceBeforeBalance": float(src_before),
            "SourceAfterBalance": float(src_after),
            "TargetBeforeBalance": float(tgt_before),
            "TargetAfterBalance": float(tgt_after),
        }
    except HTTPException:
        if conn:
            conn.rollback()
        raise
    except Exception as exc:
        if conn:
            conn.rollback()
        if _is_lock_conflict(exc):
            raise HTTPException(status_code=409, detail=_lock_conflict_detail())
        logger.error("transfer_same_branch error: %s", exc)
        raise HTTPException(status_code=503, detail=f"Lỗi kết nối database: {exc}")
    finally:
        if conn:
            conn.close()


# ── POST /transfer/cross-branch (2PC) ────────────────────────────────────────

@router.post("/transfer/cross-branch", response_model=dict, summary="Chuyển tiền khác chi nhánh (2PC)")
def transfer_cross_branch(body: TransferCrossRequest):
    """
    Chuyển tiền khác chi nhánh sử dụng Two-Phase Commit (XA Transaction).

    Flow:
      1. Kiểm tra số dư tài khoản nguồn.
      2. XA START trên cả 2 Spoke.
      3. Trừ tiền Spoke nguồn, cộng tiền Spoke đích.
      4. Ghi transaction record trên cả 2 Spoke.
      5. XA END → XA PREPARE trên cả 2 Spoke (Phase 1).
      6. Nếu cả 2 PREPARE thành công → XA COMMIT (Phase 2).
      7. Nếu bất kỳ lỗi → XA ROLLBACK toàn bộ.
    """
    src_region = _validate_region(body.source_region.value)
    tgt_region = _validate_region(body.target_region.value)

    if src_region == tgt_region:
        raise HTTPException(
            status_code=400,
            detail="Hai tài khoản cùng region, hãy dùng /transfer/same-branch",
        )

    xa_id = uuid.uuid4().hex
    src_xa = f"xa_src_{xa_id}"
    tgt_xa = f"xa_tgt_{xa_id}"
    txn_id = _gen_txn_id()
    now = datetime.now()

    _log_distributed_transaction(
        txn_id,
        body.source_account_id,
        src_region,
        body.target_account_id,
        tgt_region,
        body.amount,
        "Preparing",
        source_xa_id=src_xa,
        target_xa_id=tgt_xa,
    )

    precheck_src_conn = None
    precheck_tgt_conn = None

    # ── Phase 0: Lấy thông tin tài khoản ─────────────────────────────────────
    try:
        precheck_src_conn = get_spoke_connection(src_region)
        precheck_tgt_conn = get_spoke_connection(tgt_region)

        src_cursor = precheck_src_conn.cursor(dictionary=True)
        tgt_cursor = precheck_tgt_conn.cursor(dictionary=True)

        src_acc = _get_account(src_cursor, body.source_account_id)
        tgt_acc = _get_account(tgt_cursor, body.target_account_id)

        if src_acc["Status"] != "Active":
            raise HTTPException(status_code=400, detail="Tài khoản nguồn không Active")
        if tgt_acc["Status"] != "Active":
            raise HTTPException(status_code=400, detail="Tài khoản đích không Active")

        src_cursor.close()
        tgt_cursor.close()
    except HTTPException as exc:
        _update_distributed_transaction_state(
            txn_id,
            "Failed",
            error_message=str(exc.detail),
        )
        raise
    except Exception as exc:
        logger.error("cross_branch pre-check error: %s", exc)
        _update_distributed_transaction_state(
            txn_id,
            "Failed",
            error_message=str(exc),
        )
        raise HTTPException(status_code=503, detail=f"Lỗi kiểm tra tài khoản: {exc}")
    finally:
        if precheck_src_conn:
            precheck_src_conn.close()
        if precheck_tgt_conn:
            precheck_tgt_conn.close()

    # ── Phase 1: XA Prepare ───────────────────────────────────────────────────
    src_conn = None
    tgt_conn = None
    src_started = False
    tgt_started = False
    src_prepared = False
    tgt_prepared = False
    try:
        src_conn = get_spoke_connection(src_region)
        tgt_conn = get_spoke_connection(tgt_region)
        _set_lock_wait_timeout(src_conn)
        _set_lock_wait_timeout(tgt_conn)
        src_conn.rollback()
        tgt_conn.rollback()

        # Start both XA branches, then acquire account locks in a global order.
        src_conn.cmd_query(f"XA START '{src_xa}'")
        src_started = True
        src_cur = src_conn.cursor(dictionary=True)
        tgt_conn.cmd_query(f"XA START '{tgt_xa}'")
        tgt_started = True
        tgt_cur = tgt_conn.cursor(dictionary=True)

        locked_accounts = {}
        lock_plan = [
            (src_region, body.source_account_id, src_cur, "source"),
            (tgt_region, body.target_account_id, tgt_cur, "target"),
        ]
        for _, account_id, cursor, role in sorted(lock_plan, key=lambda item: (item[0], item[1])):
            locked_accounts[role] = _get_account_for_update(cursor, account_id)

        src_acc = locked_accounts["source"]
        tgt_acc = locked_accounts["target"]
        if src_acc["Status"] != "Active":
            raise HTTPException(status_code=400, detail="Tài khoản nguồn không Active")
        if tgt_acc["Status"] != "Active":
            raise HTTPException(status_code=400, detail="Tài khoản đích không Active")

        src_before = Decimal(str(src_acc["Balance"]))
        if body.amount > src_before:
            raise HTTPException(status_code=400, detail="Số dư tài khoản nguồn không đủ")

        src_after = src_before - body.amount
        tgt_before = Decimal(str(tgt_acc["Balance"]))
        tgt_after = tgt_before + body.amount
        _hold_locks_for_demo(body.simulate_lock_seconds)

        src_cur.execute(
            "UPDATE accounts SET Balance = %s WHERE AccountID = %s",
            (float(src_after), body.source_account_id),
        )
        src_cur.execute(
            """INSERT INTO transactions
               (TransactionID, TypeID, SourceAccountID, TargetAccountID, Amount,
                BeforeBalance, AfterBalance, Description, Status,
                SourceBranchID, TargetBranchID, StaffID, TransactionTime)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'Success', %s, %s, %s, %s)""",
            (
                txn_id, _TYPE_ID["Transfer_InterBranch"],
                body.source_account_id, None,
                float(body.amount), float(src_before), float(src_after),
                body.description,
                src_acc["BranchID"], tgt_acc["BranchID"], body.staff_id, now,
            ),
        )
        tgt_cur.execute(
            "UPDATE accounts SET Balance = %s WHERE AccountID = %s",
            (float(tgt_after), body.target_account_id),
        )
        tgt_cur.execute(
            """INSERT INTO transactions
               (TransactionID, TypeID, SourceAccountID, TargetAccountID, Amount,
                BeforeBalance, AfterBalance, Description, Status,
                SourceBranchID, TargetBranchID, StaffID, TransactionTime)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'Success', %s, %s, %s, %s)""",
            (
                txn_id + "_T", _TYPE_ID["Transfer_InterBranch"],
                None, body.target_account_id,
                float(body.amount), float(tgt_before), float(tgt_after),
                body.description,
                src_acc["BranchID"], tgt_acc["BranchID"], body.staff_id, now,
            ),
        )
        src_cur.close()
        tgt_cur.close()

        src_conn.cmd_query(f"XA END '{src_xa}'")
        src_conn.cmd_query(f"XA PREPARE '{src_xa}'")
        src_prepared = True
        _update_distributed_transaction_state(
            txn_id,
            "Preparing",
            source_prepared=True,
        )
        tgt_conn.cmd_query(f"XA END '{tgt_xa}'")
        tgt_conn.cmd_query(f"XA PREPARE '{tgt_xa}'")
        tgt_prepared = True
        _update_distributed_transaction_state(
            txn_id,
            "Prepared",
            source_prepared=True,
            target_prepared=True,
        )

    except HTTPException as exc:
        rollback_ok = True
        if src_prepared:
            rollback_ok = _xa_rollback(src_conn, src_xa) and rollback_ok
        elif src_conn and src_started:
            _xa_rollback(src_conn, src_xa)
        if tgt_prepared:
            rollback_ok = _xa_rollback(tgt_conn, tgt_xa) and rollback_ok
        elif tgt_conn and tgt_started:
            _xa_rollback(tgt_conn, tgt_xa)
        abort_message = (
            "GLOBAL_ABORT: Phase 1 participant validation failed; "
            f"treated as VOTE_NO. Rollback participants. Detail: {exc.detail}"
        )
        _update_distributed_transaction_state(
            txn_id,
            "RolledBack" if rollback_ok else "Failed",
            source_prepared=src_prepared,
            target_prepared=tgt_prepared,
            error_message=abort_message,
        )
        raise
    except Exception as exc:
        logger.error("2PC prepare phase error: %s", exc)
        rollback_ok = True
        if src_prepared:
            rollback_ok = _xa_rollback(src_conn, src_xa) and rollback_ok
        elif src_conn and src_started:
            _xa_rollback(src_conn, src_xa)
        if tgt_prepared:
            rollback_ok = _xa_rollback(tgt_conn, tgt_xa) and rollback_ok
        elif tgt_conn and tgt_started:
            _xa_rollback(tgt_conn, tgt_xa)
        abort_message = (
            "GLOBAL_ABORT: Phase 1 participant failed or timed out; "
            f"treated as VOTE_NO. Rollback participants. Detail: {exc}"
        )
        _update_distributed_transaction_state(
            txn_id,
            "RolledBack" if rollback_ok else "Failed",
            source_prepared=src_prepared,
            target_prepared=tgt_prepared,
            error_message=abort_message,
        )
        if _is_lock_conflict(exc):
            raise HTTPException(status_code=409, detail=f"2PC Prepare thất bại do khóa đồng thời: {_lock_conflict_detail()}")
        raise HTTPException(status_code=503, detail=f"2PC Prepare thất bại: {exc}")

    # ── Phase 2: XA Commit ────────────────────────────────────────────────────
    source_committed = False
    target_committed = False
    try:
        _update_distributed_transaction_state(
            txn_id,
            "CommitPending",
            error_message="GLOBAL_COMMIT: commit decision recorded; committing participants",
        )
        src_conn.cmd_query(f"XA COMMIT '{src_xa}'")
        source_committed = True
        _update_distributed_transaction_state(
            txn_id,
            "CommitPending",
            source_committed=True,
        )
        tgt_conn.cmd_query(f"XA COMMIT '{tgt_xa}'")
        target_committed = True
        _update_distributed_transaction_state(
            txn_id,
            "Committed",
            source_committed=True,
            target_committed=True,
            error_message="",
        )

        return {
            "TransactionID": txn_id,
            "Status": "Success",
            "SourceRegion": src_region,
            "TargetRegion": tgt_region,
            "SourceBeforeBalance": float(src_before),
            "SourceAfterBalance": float(src_after),
            "TargetBeforeBalance": float(tgt_before),
            "TargetAfterBalance": float(tgt_after),
        }
    except Exception as exc:
        logger.error("2PC commit phase error: %s", exc)
        _update_distributed_transaction_state(
            txn_id,
            "CommitPending",
            source_committed=source_committed,
            target_committed=target_committed,
            error_message=(
                "GLOBAL_COMMIT: Phase 2 commit failed before all participants ACKed; "
                f"will retry missing COMMIT. Detail: {exc}"
            ),
        )
        raise HTTPException(status_code=503, detail=f"2PC Commit thất bại: {exc}")
    finally:
        if src_conn:
            src_conn.close()
        if tgt_conn:
            tgt_conn.close()


@router.post("/transfer/cross-branch/recover/{transaction_id}", response_model=dict, summary="Retry commit giao dịch 2PC")
def recover_cross_branch_transfer(transaction_id: str):
    """
    Retry COMMIT cho giao dịch 2PC đã qua PREPARE nhưng lỗi trong phase commit.
    Dùng khi log Hub còn trạng thái CommitPending và participant đã online lại.
    """
    log_row = _get_distributed_transaction(transaction_id)
    if log_row["status"] not in {"Prepared", "CommitPending"}:
        return {
            "TransactionID": transaction_id,
            "Status": log_row["status"],
            "message": "Không cần recovery cho trạng thái hiện tại",
        }

    src_conn = None
    tgt_conn = None
    source_committed = bool(log_row.get("source_committed"))
    target_committed = bool(log_row.get("target_committed"))
    try:
        if not source_committed:
            src_conn = get_spoke_connection(log_row["source_region"])
            source_committed = _xa_commit_or_done(src_conn, log_row["source_xa_id"])
            _update_distributed_transaction_state(
                transaction_id,
                "CommitPending",
                source_committed=source_committed,
            )

        if not target_committed:
            tgt_conn = get_spoke_connection(log_row["target_region"])
            target_committed = _xa_commit_or_done(tgt_conn, log_row["target_xa_id"])
            _update_distributed_transaction_state(
                transaction_id,
                "CommitPending",
                target_committed=target_committed,
            )

        if source_committed and target_committed:
            _update_distributed_transaction_state(
                transaction_id,
                "Committed",
                source_committed=True,
                target_committed=True,
                error_message="",
            )
            return {"TransactionID": transaction_id, "Status": "Committed"}

        raise HTTPException(status_code=503, detail="Recovery chưa commit được đủ participants")
    except HTTPException:
        raise
    except Exception as exc:
        _update_distributed_transaction_state(
            transaction_id,
            "CommitPending",
            source_committed=source_committed,
            target_committed=target_committed,
            error_message=str(exc),
        )
        raise HTTPException(status_code=503, detail=f"Recovery thất bại: {exc}")
    finally:
        if src_conn:
            src_conn.close()
        if tgt_conn:
            tgt_conn.close()


# ── Automatic 2PC recovery ────────────────────────────────────────────────────

def _recover_prepare_abort_from_log(log_row: dict) -> dict:
    transaction_id = log_row["transaction_id"]
    src_conn = None
    tgt_conn = None
    source_rolled_back = not bool(log_row.get("source_prepared"))
    target_rolled_back = not bool(log_row.get("target_prepared"))
    try:
        if log_row.get("source_prepared") and not log_row.get("source_committed"):
            src_conn = get_spoke_connection(log_row["source_region"])
            source_rolled_back = _xa_rollback(src_conn, log_row["source_xa_id"])

        if log_row.get("target_prepared") and not log_row.get("target_committed"):
            tgt_conn = get_spoke_connection(log_row["target_region"])
            target_rolled_back = _xa_rollback(tgt_conn, log_row["target_xa_id"])

        if source_rolled_back and target_rolled_back:
            _update_distributed_transaction_state(
                transaction_id,
                "RolledBack",
                error_message="",
            )
            return {"TransactionID": transaction_id, "Status": "RolledBack"}

        _update_distributed_transaction_state(
            transaction_id,
            "Failed",
            error_message="Phase 1 abort recovery has not rolled back all prepared participants",
        )
        raise HTTPException(status_code=503, detail="Phase 1 abort recovery chưa rollback đủ participants")
    finally:
        if src_conn:
            src_conn.close()
        if tgt_conn:
            tgt_conn.close()


def recover_pending_cross_branch_transfers(limit: int = 50) -> dict:
    conn = None
    try:
        conn = get_hub_connection()
        cursor = conn.cursor(dictionary=True)
        _ensure_distributed_log_table(cursor)
        cursor.execute(
            """SELECT *
               FROM distributed_transaction_log
               WHERE status IN ('Prepared', 'CommitPending')
                 AND (source_committed = FALSE OR target_committed = FALSE)
               ORDER BY updated_at ASC, log_id ASC
               LIMIT %s""",
            (limit,),
        )
        commit_rows = cursor.fetchall()
        cursor.execute(
            """SELECT *
               FROM distributed_transaction_log
               WHERE status = 'Failed'
                 AND (source_prepared = TRUE OR target_prepared = TRUE)
                 AND source_committed = FALSE
                 AND target_committed = FALSE
               ORDER BY updated_at ASC, log_id ASC
               LIMIT %s""",
            (limit,),
        )
        abort_rows = cursor.fetchall()
        cursor.close()
    finally:
        if conn:
            conn.close()

    recovered = []
    failed = []
    for row in commit_rows:
        transaction_id = row["transaction_id"]
        try:
            recovered.append(recover_cross_branch_transfer(transaction_id))
        except Exception as exc:
            failed.append({"TransactionID": transaction_id, "error": str(exc)})

    for row in abort_rows:
        transaction_id = row["transaction_id"]
        try:
            recovered.append(_recover_prepare_abort_from_log(row))
        except Exception as exc:
            failed.append({"TransactionID": transaction_id, "error": str(exc)})

    return {
        "checked": len(commit_rows) + len(abort_rows),
        "commit_checked": len(commit_rows),
        "abort_checked": len(abort_rows),
        "recovered": recovered,
        "failed": failed,
    }


# ── GET /account/{account_id} ─────────────────────────────────────────────────

@router.get("/account/{account_id}", response_model=List[dict], summary="Lịch sử giao dịch")
def get_transaction_history(
    account_id: str,
    region: str = Query(..., description="Region của tài khoản (HN/DN/HCM)"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    """
    Lấy lịch sử giao dịch của tài khoản từ đúng Spoke.
    Cần truyền `region` để xác định spoke cần query.
    """
    region = _validate_region(region)
    conn = None
    try:
        conn = get_spoke_connection(region)
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """SELECT * FROM transactions
               WHERE SourceAccountID = %s OR TargetAccountID = %s
               ORDER BY TransactionTime DESC
               LIMIT %s OFFSET %s""",
            (account_id, account_id, limit, offset),
        )
        rows = cursor.fetchall()
        cursor.close()
        return rows
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("get_transaction_history error: %s", exc)
        raise HTTPException(status_code=503, detail=f"Lỗi kết nối database: {exc}")
    finally:
        if conn:
            conn.close()

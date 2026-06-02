from datetime import date
import os
from typing import Any, Optional

import pandas as pd
import plotly.express as px
import requests
import streamlit as st


DEFAULT_API_BASE = os.getenv("API_BASE_URL", "http://localhost:8080")
ENV_API_BASE = os.getenv("API_BASE_URL")

BRANCH_OPTIONS = {
    "B001": "B001 - Hanoi",
    "B002": "B002 - Hai Phong",
    "B003": "B003 - Lao Cai",
    "B004": "B004 - Danang",
    "B005": "B005 - Quang Nam",
    "B006": "B006 - Hue",
    "B007": "B007 - HCMC",
    "B008": "B008 - Binh Duong",
    "B009": "B009 - Vung Tau",
}

BRANCH_TO_REGION = {
    "B001": "HN",
    "B002": "HN",
    "B003": "HN",
    "B004": "DN",
    "B005": "DN",
    "B006": "DN",
    "B007": "HCM",
    "B008": "HCM",
    "B009": "HCM",
}

REGIONS = ["HN", "DN", "HCM"]


st.set_page_config(
    page_title="Distributed Banking Demo",
    page_icon="🏦",
    layout="wide",
)


def api_base() -> str:
    current = st.session_state.get("api_base")
    if ENV_API_BASE:
        if current in (None, "", "http://localhost:8080", "http://127.0.0.1:8080"):
            return ENV_API_BASE.rstrip("/")
    return (current or DEFAULT_API_BASE).rstrip("/")


def api_get(path: str, params: Optional[dict[str, Any]] = None) -> Any:
    try:
        response = requests.get(f"{api_base()}{path}", params=params, timeout=20)
        response.raise_for_status()
        return _parse_response(response)
    except requests.exceptions.ConnectionError:
        st.error(f"Cannot connect to API server at {api_base()}. Start FastAPI on port 8080.")
    except requests.exceptions.HTTPError as exc:
        st.error(f"API error: {_extract_error(exc.response)}")
    except Exception as exc:
        st.error(f"Unexpected error: {exc}")
    return None


def api_get_optional(path: str, params: Optional[dict[str, Any]] = None) -> Any:
    try:
        response = requests.get(f"{api_base()}{path}", params=params, timeout=20)
        if response.status_code == 404:
            return None
        response.raise_for_status()
        return _parse_response(response)
    except requests.exceptions.ConnectionError:
        st.error(f"Cannot connect to API server at {api_base()}. Start FastAPI on port 8080.")
    except requests.exceptions.HTTPError as exc:
        st.error(f"API error: {_extract_error(exc.response)}")
    except Exception as exc:
        st.error(f"Unexpected error: {exc}")
    return None


def api_post(path: str, body: dict[str, Any]) -> Any:
    try:
        response = requests.post(f"{api_base()}{path}", json=body, timeout=30)
        response.raise_for_status()
        return _parse_response(response)
    except requests.exceptions.ConnectionError:
        st.error(f"Cannot connect to API server at {api_base()}.")
    except requests.exceptions.HTTPError as exc:
        st.error(f"API error: {_extract_error(exc.response)}")
    except Exception as exc:
        st.error(f"Unexpected error: {exc}")
    return None


def _extract_error(response: requests.Response) -> str:
    payload = _parse_response(response)
    if isinstance(payload, dict) and "detail" in payload:
        return str(payload["detail"])
    if isinstance(payload, (dict, list)):
        return str(payload)
    if isinstance(payload, str) and payload:
        return payload
    return response.text or f"HTTP {response.status_code}"


def _parse_response(response: requests.Response) -> Any:
    try:
        content_type = response.headers.get("content-type", "")
        if "application/json" in content_type.lower():
            return response.json()
        text = response.text.strip()
        if not text:
            return None
        try:
            return response.json()
        except ValueError:
            return text
    except Exception:
        return response.text or f"HTTP {response.status_code}"


def money(value: Any) -> str:
    try:
        return f"{float(value):,.0f} VND"
    except (TypeError, ValueError):
        return "0 VND"


def as_df(data: Any) -> pd.DataFrame:
    if not data:
        return pd.DataFrame()
    if isinstance(data, list):
        return pd.DataFrame(data)
    return pd.DataFrame([data])


def show_table(data: Any, empty_message: str = "No data.") -> pd.DataFrame:
    df = as_df(data)
    if df.empty:
        st.info(empty_message)
    else:
        st.dataframe(df, use_container_width=True, hide_index=True)
    return df


def branch_select(label: str, key: str, include_all: bool = False) -> str:
    options = list(BRANCH_OPTIONS.keys())
    if include_all:
        options = ["All"] + options
    return st.selectbox(
        label,
        options,
        format_func=lambda x: "All branches" if x == "All" else BRANCH_OPTIONS[x],
        key=key,
    )


def region_for_branch(branch_id: str) -> str:
    return BRANCH_TO_REGION.get(branch_id, "HN")


def load_accounts(limit: int = 500) -> list[dict[str, Any]]:
    data = api_get("/accounts/", params={"limit": limit})
    return data if isinstance(data, list) else []


def account_options(accounts: list[dict[str, Any]]) -> list[str]:
    return [
        f"{row.get('AccountID')} | {row.get('AccountNumber')} | {row.get('BranchID')} | {money(row.get('Balance'))}"
        for row in accounts
    ]


def account_id_from_option(option: str) -> str:
    return option.split("|", 1)[0].strip()


def region_from_account_option(option: str) -> str:
    parts = [p.strip() for p in option.split("|")]
    return region_for_branch(parts[2]) if len(parts) >= 3 else "HN"


def lookup_account(account_id: str) -> Optional[dict[str, Any]]:
    account_id = account_id.strip()
    if not account_id:
        return None
    data = api_get_optional(f"/accounts/lookup/{account_id}")
    return data if isinstance(data, dict) else None


def show_account_lookup(account_id: str, label: str) -> Optional[dict[str, Any]]:
    account_id = account_id.strip()
    if not account_id:
        return None

    data = lookup_account(account_id)
    if not data:
        st.warning("Tài khoản không tồn tại")
        return None

    st.markdown(f"**{label}**")
    st.write(f"{data.get('CustomerName') or 'Unknown customer'}")
    st.caption(
        f"{data.get('AccountID')} | {data.get('BranchID')} - "
        f"{data.get('BranchName') or 'Unknown branch'} | {data.get('region')}"
    )
    st.metric("Balance", money(data.get("Balance")))
    return data


st.sidebar.title("Distributed Banking")
st.sidebar.text_input("API base URL", value=DEFAULT_API_BASE, key="api_base")
st.sidebar.caption("Backend expected at localhost:8080")

st.title("Distributed Banking Hub-Spoke Demo")
st.caption("Streamlit UI backed by FastAPI, MySQL Hub, and 3 Spokes.")

tab_dashboard, tab_customers, tab_accounts, tab_transactions, tab_reports, tab_health = st.tabs(
    ["🏠 Dashboard", "👥 Customers", "💳 Accounts", "💸 Transactions", "📊 Reports", "🔧 Health Check"]
)


with tab_dashboard:
    st.subheader("System overview")
    summary = api_get("/reports/summary")
    if summary:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Customers", f"{summary.get('total_customers', 0):,}")
        c2.metric("Accounts", f"{summary.get('total_accounts', 0):,}")
        c3.metric("Total balance", money(summary.get("total_balance")))
        c4.metric("Transactions", f"{summary.get('total_transactions', 0):,}")

    st.subheader("Database status")
    health = api_get("/health")
    if health:
        nodes = health.get("nodes", {})
        cols = st.columns(4)
        labels = [("hub", "Hub"), ("spoke_HN", "HN"), ("spoke_DN", "DN"), ("spoke_HCM", "HCM")]
        for col, (key, label) in zip(cols, labels):
            status = nodes.get(key, "unknown")
            badge = "OK" if status == "ok" else status
            color = "#15803d" if status == "ok" else "#b91c1c"
            col.markdown(
                f"""
                <div style="
                    border-radius: 12px;
                    padding: 1rem 1.1rem;
                    background: {'#e9f9ef' if status == 'ok' else '#fde8e8'};
                    border: 1px solid {'#b7ebc6' if status == 'ok' else '#f5b5b5'};
                    color: {color};
                    font-weight: 600;
                ">
                    {label}: {badge}
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.subheader("Balance by branch")
    balance = api_get("/reports/total-balance")
    if balance and balance.get("by_branch"):
        df = pd.DataFrame(balance["by_branch"])
        st.plotly_chart(
            px.bar(df, x="BranchID", y="branch_balance", color="BranchID", text="num_accounts"),
            use_container_width=True,
        )


with tab_customers:
    st.subheader("Customer management")
    list_tab, create_tab = st.tabs(["Customer list", "Create customer"])

    with list_tab:
        st.caption("Source: Hub `all_customers` view. Default shows all branches; use filter to narrow by branch.")
        branch_id = branch_select("Filter by branch", "customer_filter_branch", include_all=True)
        params = {"limit": 500}
        if branch_id != "All":
            params["branch_id"] = branch_id
        data = api_get("/customers/", params=params)
        df = show_table(data, "No customers found.")
        st.caption(f"Rows: {len(df)}")

    with create_tab:
        with st.form("create_customer"):
            c1, c2 = st.columns(2)
            full_name = c1.text_input("Full name", placeholder="Nguyen Van A")
            birth_date = c1.date_input("Birth date", value=date(1990, 1, 1))
            gender = c1.selectbox("Gender", ["M", "F"])
            identity = c2.text_input("Identity number")
            phone = c2.text_input("Phone")
            email = c2.text_input("Email")
            branch_id = branch_select("Branch", "customer_branch")
            address = st.text_input("Address")
            st.caption("Customer ID will be generated automatically by the backend.")

            if st.form_submit_button("Create customer", use_container_width=True):
                if not full_name:
                    st.warning("Full name is required.")
                else:
                    result = api_post(
                        "/customers/",
                        {
                            "FullName": full_name.strip(),
                            "BirthDate": birth_date.isoformat(),
                            "Gender": gender,
                            "Address": address.strip() or None,
                            "PhoneNumber": phone.strip() or None,
                            "IdentityNumber": identity.strip() or None,
                            "Email": email.strip() or None,
                            "BranchID": branch_id,
                        },
                    )
                    if result:
                        st.success(f"Created customer {result.get('CustomerID')} in region {result.get('region')}.")


with tab_accounts:
    st.subheader("Account management")
    list_tab, create_tab, lookup_tab, history_tab = st.tabs(
        ["Account list", "Open account", "Balance lookup", "Transaction history"]
    )

    with list_tab:
        c1, c2, c3 = st.columns(3)
        branch_id = c1.selectbox(
            "Filter by branch",
            ["All"] + list(BRANCH_OPTIONS.keys()),
            format_func=lambda x: "All branches" if x == "All" else BRANCH_OPTIONS[x],
        )
        customer_id = c2.text_input("Filter by customer ID")
        status = c3.selectbox("Status", ["All", "Active", "Closed", "Suspended"])
        params = {"limit": 500}
        if branch_id != "All":
            params["branch_id"] = branch_id
        if customer_id:
            params["customer_id"] = customer_id.strip()
        if status != "All":
            params["status"] = status
        show_table(api_get("/accounts/", params=params), "No accounts found.")

    with create_tab:
        customers = api_get("/customers/", params={"limit": 500})
        customer_ids = [row["CustomerID"] for row in customers] if isinstance(customers, list) else []
        with st.form("create_account"):
            c1, c2 = st.columns(2)
            account_number = c1.text_input("Account number", placeholder="1000000050")
            customer_id = c1.selectbox("Customer", customer_ids) if customer_ids else c1.text_input("Customer ID")
            account_type = c2.selectbox("Account type", ["Savings", "Checking", "Investment"])
            branch_id = branch_select("Branch", "account_branch")
            open_date = c2.date_input("Open date", value=date.today())

            if st.form_submit_button("Open account", use_container_width=True):
                if not account_number or not customer_id:
                    st.warning("Account number and customer are required.")
                else:
                    result = api_post(
                        "/accounts/",
                        {
                            "AccountNumber": account_number.strip(),
                            "CustomerID": customer_id.strip(),
                            "BranchID": branch_id,
                            "AccountType": account_type,
                            "OpenDate": open_date.isoformat(),
                            "Status": "Active",
                        },
                    )
                    if result:
                        st.success(f"Opened account {result.get('AccountID')} in region {result.get('region')}.")

    with lookup_tab:
        c1, c2 = st.columns([2, 1])
        account_id = c1.text_input("Account ID", key="balance_account_id")
        region = c2.selectbox("Region", REGIONS, key="balance_region")
        if st.button("Lookup balance", use_container_width=True):
            if account_id:
                data = api_get(f"/accounts/{account_id.strip()}", params={"region": region})
                if data:
                    st.metric("Balance", money(data.get("Balance")))
                    st.json(data)

    with history_tab:
        c1, c2 = st.columns([2, 1])
        account_id = c1.text_input("Account ID", key="history_account_id")
        region = c2.selectbox("Region", REGIONS, key="history_region")
        if st.button("Load history", use_container_width=True):
            if account_id:
                show_table(
                    api_get(f"/transactions/account/{account_id.strip()}", params={"region": region, "limit": 100}),
                    "No transactions found.",
                )


with tab_transactions:
    st.subheader("Transactions")
    accounts = load_accounts()
    options = account_options(accounts)
    dep_tab, wd_tab, same_tab, cross_tab, log_tab = st.tabs(
        ["Deposit", "Withdraw", "Same branch transfer", "Cross branch transfer (2PC)", "2PC log"]
    )

    with dep_tab:
        with st.form("deposit_form"):
            selected = st.selectbox("Account", options, key="deposit_account") if options else st.text_input("Account ID")
            amount = st.number_input("Amount", min_value=1000.0, value=100000.0, step=10000.0, key="deposit_amount")
            description = st.text_input("Description", value="Cash deposit")
            if st.form_submit_button("Deposit", use_container_width=True):
                account_id = account_id_from_option(selected) if options else selected.strip()
                region = region_from_account_option(selected) if options else "HN"
                result = api_post(
                    "/transactions/deposit",
                    {"account_id": account_id, "region": region, "amount": amount, "description": description},
                )
                if result:
                    st.success(f"Deposit success. Transaction ID: {result.get('TransactionID')}")
                    st.json(result)

    with wd_tab:
        with st.form("withdraw_form"):
            selected = st.selectbox("Account", options, key="withdraw_account") if options else st.text_input("Account ID")
            amount = st.number_input("Amount", min_value=1000.0, value=100000.0, step=10000.0, key="withdraw_amount")
            description = st.text_input("Description", value="Cash withdrawal")
            if st.form_submit_button("Withdraw", use_container_width=True):
                account_id = account_id_from_option(selected) if options else selected.strip()
                region = region_from_account_option(selected) if options else "HN"
                result = api_post(
                    "/transactions/withdraw",
                    {"account_id": account_id, "region": region, "amount": amount, "description": description},
                )
                if result:
                    st.success(f"Withdraw success. Transaction ID: {result.get('TransactionID')}")
                    st.json(result)

    with same_tab:
        with st.form("same_transfer_form"):
            region = st.selectbox("Region", REGIONS, key="same_region")
            source = st.text_input("Source account ID")
            target = st.text_input("Target account ID")
            amount = st.number_input("Amount", min_value=1000.0, value=100000.0, step=10000.0, key="same_amount")
            description = st.text_input("Description", value="Internal transfer")
            lock_seconds = st.number_input("2PL lock hold seconds", min_value=0, max_value=30, value=0, step=1, key="same_lock_seconds")
            if st.form_submit_button("Transfer", use_container_width=True):
                result = api_post(
                    "/transactions/transfer/same-branch",
                    {
                        "source_account_id": source.strip(),
                        "target_account_id": target.strip(),
                        "region": region,
                        "amount": amount,
                        "description": description,
                        "simulate_lock_seconds": lock_seconds,
                    },
                )
                if result:
                    st.success(f"Transfer success. Transaction ID: {result.get('TransactionID')}")
                    st.json(result)

    with cross_tab:
        c1, c2 = st.columns(2)
        source = c1.text_input("Source account ID", placeholder="ACC001", key="cross_source_account")
        target = c2.text_input("Target account ID", placeholder="ACC016", key="cross_target_account")

        with c1:
            source_info = show_account_lookup(source, "Source account")
        with c2:
            target_info = show_account_lookup(target, "Target account")

        amount = st.number_input("Amount", min_value=1000.0, value=1000000.0, step=100000.0, key="cross_amount")
        description = st.text_input("Description", value="Cross-branch transfer", key="cross_description")
        lock_seconds = st.number_input("2PL lock hold seconds", min_value=0, max_value=30, value=0, step=1, key="cross_lock_seconds")
        if st.button("Execute 2PC transfer", use_container_width=True):
            if not source_info or not target_info:
                st.warning("Tài khoản không tồn tại")
            elif source_info["AccountID"] == target_info["AccountID"]:
                st.warning("Source and target accounts must be different.")
            elif source_info["region"] == target_info["region"]:
                st.warning("Source and target regions must be different for 2PC transfer.")
            else:
                payload = {
                    "source_account_id": source_info["AccountID"],
                    "source_region": source_info["region"],
                    "target_account_id": target_info["AccountID"],
                    "target_region": target_info["region"],
                    "amount": amount,
                    "description": description,
                    "simulate_lock_seconds": lock_seconds,
                }
                result = api_post(
                    "/transactions/transfer/cross-branch",
                    payload,
                )
                if result:
                    st.success(f"2PC transfer committed. Transaction ID: {result.get('TransactionID')}")
                    st.json(result)

    with log_tab:
        recover_txn_id = st.text_input("Recover CommitPending Transaction ID", key="recover_2pc_txn")
        if st.button("Retry 2PC commit", use_container_width=True):
            if recover_txn_id.strip():
                result = api_post(f"/transactions/transfer/cross-branch/recover/{recover_txn_id.strip()}", {})
                if result:
                    st.success(f"Recovery status: {result.get('Status')}")
                    st.json(result)
        if st.button("Refresh 2PC log", use_container_width=True):
            st.rerun()
        show_table(api_get("/reports/distributed-transaction-log", params={"limit": 100}), "No 2PC logs found.")


with tab_reports:
    st.subheader("Reports")
    balance_tab, top_tab, multi_tab, cross_tab, time_tab = st.tabs(
        ["Total balance", "Top customers", "Multi-branch customers", "Cross-branch transfers", "Transactions by time"]
    )

    with balance_tab:
        data = api_get("/reports/total-balance")
        if data:
            st.metric("Total balance", money(data.get("total_balance")))
            df = show_table(data.get("by_branch"), "No branch balance data.")
            if not df.empty:
                st.plotly_chart(px.bar(df, x="BranchID", y="branch_balance", color="BranchID"), use_container_width=True)

    with top_tab:
        limit = st.slider("Limit", 5, 50, 10)
        data = api_get("/reports/top-customers", params={"limit": limit})
        df = show_table(data, "No ranking data.")
        if not df.empty and {"FullName", "total_balance"}.issubset(df.columns):
            st.plotly_chart(px.bar(df.head(10), x="FullName", y="total_balance", color="BranchID"), use_container_width=True)

    with multi_tab:
        show_table(api_get("/reports/multi-branch-customers"), "No customers with accounts in multiple branches.")

    with cross_tab:
        show_table(api_get("/reports/cross-transfers", params={"limit": 200}), "No cross-branch transfers.")

    with time_tab:
        group_by = st.selectbox("Group by", ["day", "month", "year"])
        data = api_get("/reports/transaction-stats", params={"group_by": group_by})
        df = show_table(data, "No transaction statistics.")
        if not df.empty:
            chart_cols = [c for c in ["deposits", "withdrawals", "internal_transfers", "cross_transfers"] if c in df.columns]
            if chart_cols:
                fig = px.bar(df, x="period", y=chart_cols, barmode="stack")
                st.plotly_chart(fig, use_container_width=True)


with tab_health:
    st.subheader("Health check")
    if st.button("Refresh health", use_container_width=True):
        st.rerun()
    health = api_get("/health")
    if health:
        st.metric("Overall status", health.get("status", "unknown"))
        nodes = health.get("nodes", {})
        for node, status in nodes.items():
            st.success(f"{node}: OK") if status == "ok" else st.error(f"{node}: {status}")
        with st.expander("Raw response"):
            st.json(health)

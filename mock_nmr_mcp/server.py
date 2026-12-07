"""Mock NMR Workplace Finance MCP server for local development.

Provides synthetic read-only tools with data for 5 demo employees.
Run standalone:  python -m mock_nmr_mcp.server
Or auto-launched by the backend when USE_MOCK_MCP=true.
"""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

# ---------------------------------------------------------------------------
# Synthetic data
# ---------------------------------------------------------------------------

STOCK_HOLDINGS = {
    "E1001": {"employee_id": "E1001", "name": "Aiko Mori", "shares_toyota": 1250, "avg_cost_basis": 142.30, "current_price": 178.65, "currency": "USD", "as_of": "2026-11-25"},
    "E1002": {"employee_id": "E1002", "name": "Kenji Sato", "shares_toyota": 480, "avg_cost_basis": 155.10, "current_price": 178.65, "currency": "USD", "as_of": "2026-11-25"},
    "E1003": {"employee_id": "E1003", "name": "Yui Tanaka", "shares_toyota": 2100, "avg_cost_basis": 131.55, "current_price": 178.65, "currency": "USD", "as_of": "2026-11-25"},
    "E1004": {"employee_id": "E1004", "name": "Michael Chen", "shares_toyota": 820, "avg_cost_basis": 149.80, "current_price": 178.65, "currency": "USD", "as_of": "2026-11-25"},
    "E1005": {"employee_id": "E1005", "name": "Sarah Williams", "shares_toyota": 5400, "avg_cost_basis": 118.20, "current_price": 178.65, "currency": "USD", "as_of": "2026-11-25"},
}

PENSION_BALANCES = {
    "E1001": {"employee_id": "E1001", "plan": "Toyota Defined Benefit Pension", "current_balance": 187450.00, "vested_pct": 100, "projected_annual_benefit": 24300.00, "retirement_eligible_date": "2038-04-01", "currency": "USD", "as_of": "2026-11-25"},
    "E1002": {"employee_id": "E1002", "plan": "Toyota Defined Benefit Pension", "current_balance": 92300.50, "vested_pct": 80, "projected_annual_benefit": 15200.00, "retirement_eligible_date": "2042-09-15", "currency": "USD", "as_of": "2026-11-25"},
    "E1003": {"employee_id": "E1003", "plan": "Toyota Defined Benefit Pension", "current_balance": 134780.25, "vested_pct": 100, "projected_annual_benefit": 19800.00, "retirement_eligible_date": "2040-01-10", "currency": "USD", "as_of": "2026-11-25"},
    "E1004": {"employee_id": "E1004", "plan": "Toyota Defined Benefit Pension", "current_balance": 110500.00, "vested_pct": 90, "projected_annual_benefit": 17100.00, "retirement_eligible_date": "2041-06-30", "currency": "USD", "as_of": "2026-11-25"},
    "E1005": {"employee_id": "E1005", "plan": "Toyota Defined Benefit Pension", "current_balance": 345200.75, "vested_pct": 100, "projected_annual_benefit": 48500.00, "retirement_eligible_date": "2033-12-01", "currency": "USD", "as_of": "2026-11-25"},
}

WELLNESS_SUMMARIES = {
    "E1001": {"employee_id": "E1001", "financial_health_score": 82, "emergency_fund_months": 5.2, "debt_to_income_ratio": 0.18, "retirement_readiness": "On track", "next_coaching_session": "2026-12-10", "available_programs": ["Student Loan Assistance", "Emergency Savings Match", "Financial Planning Consultation"]},
    "E1002": {"employee_id": "E1002", "financial_health_score": 68, "emergency_fund_months": 2.8, "debt_to_income_ratio": 0.31, "retirement_readiness": "Needs attention", "next_coaching_session": "2026-12-03", "available_programs": ["Debt Management Workshop", "Emergency Savings Match", "Budget Planning Tool"]},
    "E1003": {"employee_id": "E1003", "financial_health_score": 91, "emergency_fund_months": 8.1, "debt_to_income_ratio": 0.09, "retirement_readiness": "Ahead of schedule", "next_coaching_session": None, "available_programs": ["Advanced Investment Education", "Tax Optimization Review"]},
    "E1004": {"employee_id": "E1004", "financial_health_score": 74, "emergency_fund_months": 3.5, "debt_to_income_ratio": 0.24, "retirement_readiness": "On track", "next_coaching_session": "2026-12-15", "available_programs": ["Home Buying Assistance", "Financial Planning Consultation", "Emergency Savings Match"]},
    "E1005": {"employee_id": "E1005", "financial_health_score": 95, "emergency_fund_months": 12.0, "debt_to_income_ratio": 0.05, "retirement_readiness": "Ahead of schedule", "next_coaching_session": None, "available_programs": ["Estate Planning Consultation", "Executive Deferred Compensation Review"]},
}

CUSTODY_ACCOUNTS = {
    "E1001": {"employee_id": "E1001", "accounts": [{"account_id": "CUS-10011", "type": "Brokerage", "balance": 45200.00, "currency": "USD"}, {"account_id": "CUS-10012", "type": "IRA", "balance": 78900.00, "currency": "USD"}]},
    "E1002": {"employee_id": "E1002", "accounts": [{"account_id": "CUS-10021", "type": "Brokerage", "balance": 12300.00, "currency": "USD"}]},
    "E1003": {"employee_id": "E1003", "accounts": [{"account_id": "CUS-10031", "type": "Brokerage", "balance": 98500.00, "currency": "USD"}, {"account_id": "CUS-10032", "type": "IRA", "balance": 142000.00, "currency": "USD"}, {"account_id": "CUS-10033", "type": "Roth IRA", "balance": 67800.00, "currency": "USD"}]},
    "E1004": {"employee_id": "E1004", "accounts": [{"account_id": "CUS-10041", "type": "Brokerage", "balance": 31200.00, "currency": "USD"}, {"account_id": "CUS-10042", "type": "IRA", "balance": 55400.00, "currency": "USD"}]},
    "E1005": {"employee_id": "E1005", "accounts": [{"account_id": "CUS-10051", "type": "Brokerage", "balance": 234500.00, "currency": "USD"}, {"account_id": "CUS-10052", "type": "IRA", "balance": 189000.00, "currency": "USD"}, {"account_id": "CUS-10053", "type": "Roth IRA", "balance": 112000.00, "currency": "USD"}, {"account_id": "CUS-10054", "type": "Trust", "balance": 310000.00, "currency": "USD"}]},
}

EQUITY_GRANTS = {
    "E1001": {"employee_id": "E1001", "grants": [
        {"grant_id": "RSU-2024-1001", "type": "RSU", "grant_date": "2024-03-15", "total_shares": 500, "vested_shares": 125, "unvested_shares": 375, "grant_price": 148.50, "current_price": 178.65, "currency": "USD"},
        {"grant_id": "RSU-2025-1001", "type": "RSU", "grant_date": "2025-03-15", "total_shares": 600, "vested_shares": 0, "unvested_shares": 600, "grant_price": 165.20, "current_price": 178.65, "currency": "USD"},
    ]},
    "E1002": {"employee_id": "E1002", "grants": [
        {"grant_id": "RSU-2024-1002", "type": "RSU", "grant_date": "2024-06-01", "total_shares": 200, "vested_shares": 50, "unvested_shares": 150, "grant_price": 152.00, "current_price": 178.65, "currency": "USD"},
    ]},
    "E1003": {"employee_id": "E1003", "grants": [
        {"grant_id": "RSU-2023-1003", "type": "RSU", "grant_date": "2023-01-10", "total_shares": 800, "vested_shares": 400, "unvested_shares": 400, "grant_price": 128.75, "current_price": 178.65, "currency": "USD"},
        {"grant_id": "OPT-2024-1003", "type": "Stock Option", "grant_date": "2024-07-01", "total_shares": 1000, "vested_shares": 250, "unvested_shares": 750, "grant_price": 155.00, "current_price": 178.65, "currency": "USD"},
    ]},
    "E1004": {"employee_id": "E1004", "grants": [
        {"grant_id": "RSU-2025-1004", "type": "RSU", "grant_date": "2025-01-15", "total_shares": 300, "vested_shares": 0, "unvested_shares": 300, "grant_price": 160.40, "current_price": 178.65, "currency": "USD"},
    ]},
    "E1005": {"employee_id": "E1005", "grants": [
        {"grant_id": "RSU-2022-1005", "type": "RSU", "grant_date": "2022-04-01", "total_shares": 2000, "vested_shares": 1500, "unvested_shares": 500, "grant_price": 115.90, "current_price": 178.65, "currency": "USD"},
        {"grant_id": "RSU-2024-1005", "type": "RSU", "grant_date": "2024-04-01", "total_shares": 1500, "vested_shares": 375, "unvested_shares": 1125, "grant_price": 150.10, "current_price": 178.65, "currency": "USD"},
        {"grant_id": "OPT-2023-1005", "type": "Stock Option", "grant_date": "2023-10-01", "total_shares": 3000, "vested_shares": 1500, "unvested_shares": 1500, "grant_price": 138.00, "current_price": 178.65, "currency": "USD"},
    ]},
}

VESTING_SCHEDULES = {
    "E1001": {"employee_id": "E1001", "schedules": [
        {"grant_id": "RSU-2024-1001", "events": [
            {"date": "2025-03-15", "shares": 125, "status": "Vested"},
            {"date": "2026-03-15", "shares": 125, "status": "Vested"},
            {"date": "2027-03-15", "shares": 125, "status": "Upcoming"},
            {"date": "2028-03-15", "shares": 125, "status": "Upcoming"},
        ]},
        {"grant_id": "RSU-2025-1001", "events": [
            {"date": "2026-03-15", "shares": 150, "status": "Vested"},
            {"date": "2027-03-15", "shares": 150, "status": "Upcoming"},
            {"date": "2028-03-15", "shares": 150, "status": "Upcoming"},
            {"date": "2029-03-15", "shares": 150, "status": "Upcoming"},
        ]},
    ]},
    "E1002": {"employee_id": "E1002", "schedules": [
        {"grant_id": "RSU-2024-1002", "events": [
            {"date": "2025-06-01", "shares": 50, "status": "Vested"},
            {"date": "2026-06-01", "shares": 50, "status": "Vested"},
            {"date": "2027-06-01", "shares": 50, "status": "Upcoming"},
            {"date": "2028-06-01", "shares": 50, "status": "Upcoming"},
        ]},
    ]},
    "E1003": {"employee_id": "E1003", "schedules": [
        {"grant_id": "RSU-2023-1003", "events": [
            {"date": "2024-01-10", "shares": 200, "status": "Vested"},
            {"date": "2025-01-10", "shares": 200, "status": "Vested"},
            {"date": "2026-01-10", "shares": 200, "status": "Vested"},
            {"date": "2027-01-10", "shares": 200, "status": "Upcoming"},
        ]},
        {"grant_id": "OPT-2024-1003", "events": [
            {"date": "2025-07-01", "shares": 250, "status": "Vested"},
            {"date": "2026-07-01", "shares": 250, "status": "Vested"},
            {"date": "2027-07-01", "shares": 250, "status": "Upcoming"},
            {"date": "2028-07-01", "shares": 250, "status": "Upcoming"},
        ]},
    ]},
    "E1004": {"employee_id": "E1004", "schedules": [
        {"grant_id": "RSU-2025-1004", "events": [
            {"date": "2026-01-15", "shares": 75, "status": "Vested"},
            {"date": "2027-01-15", "shares": 75, "status": "Upcoming"},
            {"date": "2028-01-15", "shares": 75, "status": "Upcoming"},
            {"date": "2029-01-15", "shares": 75, "status": "Upcoming"},
        ]},
    ]},
    "E1005": {"employee_id": "E1005", "schedules": [
        {"grant_id": "RSU-2022-1005", "events": [
            {"date": "2023-04-01", "shares": 500, "status": "Vested"},
            {"date": "2024-04-01", "shares": 500, "status": "Vested"},
            {"date": "2025-04-01", "shares": 500, "status": "Vested"},
            {"date": "2026-04-01", "shares": 500, "status": "Upcoming"},
        ]},
        {"grant_id": "RSU-2024-1005", "events": [
            {"date": "2025-04-01", "shares": 375, "status": "Vested"},
            {"date": "2026-04-01", "shares": 375, "status": "Vested"},
            {"date": "2027-04-01", "shares": 375, "status": "Upcoming"},
            {"date": "2028-04-01", "shares": 375, "status": "Upcoming"},
        ]},
        {"grant_id": "OPT-2023-1005", "events": [
            {"date": "2024-10-01", "shares": 750, "status": "Vested"},
            {"date": "2025-10-01", "shares": 750, "status": "Vested"},
            {"date": "2026-10-01", "shares": 750, "status": "Upcoming"},
            {"date": "2027-10-01", "shares": 750, "status": "Upcoming"},
        ]},
    ]},
}


# ---------------------------------------------------------------------------
# MCP server definition
# ---------------------------------------------------------------------------

mcp = FastMCP(
    "NMR Workplace Finance Platform",
    instructions="Workplace finance services for Toyota employees – stock ownership, pension, wellness, custody, and equity compensation.",
)


@mcp.tool()
def get_stock_holdings(employee_id: str) -> dict:
    """Get the employee stock ownership plan (ESOP) holdings for the given employee, including share count, cost basis, and current market price."""
    data = STOCK_HOLDINGS.get(employee_id)
    if not data:
        return {"error": f"No stock holdings found for employee {employee_id}"}
    return data


@mcp.tool()
def get_pension_balance(employee_id: str) -> dict:
    """Get the corporate pension plan balance and projected annual benefit for the given employee."""
    data = PENSION_BALANCES.get(employee_id)
    if not data:
        return {"error": f"No pension data found for employee {employee_id}"}
    return data


@mcp.tool()
def get_wellness_summary(employee_id: str) -> dict:
    """Get the financial wellness summary for the given employee, including health score, emergency fund coverage, debt ratio, retirement readiness, and available programs."""
    data = WELLNESS_SUMMARIES.get(employee_id)
    if not data:
        return {"error": f"No wellness data found for employee {employee_id}"}
    return data


@mcp.tool()
def get_custody_accounts(employee_id: str) -> dict:
    """Get the trust and custody accounts for the given employee, listing account types and balances."""
    data = CUSTODY_ACCOUNTS.get(employee_id)
    if not data:
        return {"error": f"No custody accounts found for employee {employee_id}"}
    return data


@mcp.tool()
def get_equity_grants(employee_id: str) -> dict:
    """Get all equity compensation grants (RSUs, stock options) for the given employee, including vested and unvested shares."""
    data = EQUITY_GRANTS.get(employee_id)
    if not data:
        return {"error": f"No equity grants found for employee {employee_id}"}
    return data


@mcp.tool()
def get_vesting_schedule(employee_id: str) -> dict:
    """Get the vesting schedule for all equity grants for the given employee, showing past and upcoming vesting dates and share amounts."""
    data = VESTING_SCHEDULES.get(employee_id)
    if not data:
        return {"error": f"No vesting schedule found for employee {employee_id}"}
    return data


# ---------------------------------------------------------------------------
# Entry-point
# ---------------------------------------------------------------------------

def run_mock_server(host: str = "0.0.0.0", port: int = 9000):
    """Start the mock MCP server on the given host/port."""
    import uvicorn

    # Use streamable HTTP transport
    app = mcp.streamable_http_app()
    uvicorn.run(app, host=host, port=port, log_level="info")


if __name__ == "__main__":
    run_mock_server()

from fastapi import APIRouter, Depends, UploadFile, File, HTTPException
from typing import List, Dict, Any, Optional, Tuple
import logging
import re

import pandas as pd
import io

from backend.app.services.portfolio_engine import calculate_positions_from_df, calculate_cashflow_waterfall, derive_cash_balance, empty_data_quality
from backend.app.services.realised_pnl import CORPORATE_ACTION
from backend.app.services.statement_service import (
    find_latest_download_files,
    get_or_load_trade_df as _load_trade_df,
    get_or_load_transaction_df as _load_transaction_df,
    get_trades_store,
    parse_file_date,
)
from backend.app.services.ticker_service import find_unresolved_symbols, load_ticker_mappings, resolve_ticker
from backend.app.schemas.portfolio import PortfolioSummary, CashflowItem, TradeActivityItem
from backend.app.core.config import settings
from backend.app.core.security import get_current_user
from backend.app.core.diagnostics import log_data_quality
from backend.app.core.tracing import span

router = APIRouter(prefix="/trades", tags=["trades"])

logger = logging.getLogger(__name__)

_store = get_trades_store()
# Aliases kept for existing test fixtures that seed/clear per-user state directly.
_LAST_TRADE_DF = _store._trade_df
_LAST_TRANSACTION_DF = _store._transaction_df
_LAST_TRADE_FILENAME = _store._trade_filename
_LAST_TRANSACTION_FILENAME = _store._transaction_filename
_USER_MANUAL_UPLOAD = _store._manual_upload

UNKNOWN_FILL = "—"
_CURRENCY_SYMBOLS = {'USD': '$', 'GBP': '£', 'EUR': '€'}
# Consideration is rounded to 2dp, so a scaled Price never matches it exactly. 1% absorbs that
# rounding while staying far tighter than the 100x gap between a minor- and major-unit reading.
_FILL_SCALE_TOLERANCE = 0.01

def _to_amount(value: Any) -> float:
    """Coerce a statement cell to a float, tolerating currency symbols and thousands separators."""
    parsed = pd.to_numeric(re.sub(r'[£$€,\s]', '', str(value)), errors='coerce')
    return float(parsed) if pd.notnull(parsed) else float('nan')

def normalise_fill_price(price: Any, qty: Any, consideration: Any, currency: Any) -> str:
    """Render IG's `Price` cell as a per-share price carrying its own currency symbol.

    IG quotes `Price` in minor units (cents for USD, pence for GBX) with no marker, so 25808.0
    means $258.08. The row's own `Consideration` is gross and denominated in the same currency as
    `Price`, so `Consideration / Quantity` is a per-share reference that settles the 1x-vs-100x
    question without a network call. A row that cannot be settled that way returns `—`, because a
    bare figure here may be wrong by two orders of magnitude.
    """
    price = _to_amount(price)
    quantity = abs(_to_amount(qty))
    reference = abs(_to_amount(consideration))
    if not (price > 0 and quantity > 0 and reference > 0):
        return UNKNOWN_FILL

    per_share = reference / quantity
    scale = min((1.0, 0.01), key=lambda s: abs(price * s - per_share))
    scaled = price * scale
    if abs(scaled - per_share) > _FILL_SCALE_TOLERANCE * per_share:
        return UNKNOWN_FILL

    code = str(currency).strip().upper() if pd.notnull(currency) else ''
    symbol = _CURRENCY_SYMBOLS.get(code)
    return f"{symbol}{scaled:,.2f}" if symbol else f"{scaled:,.2f} {code}".strip()

def extract_trade_activities(df: pd.DataFrame, limit: Optional[int] = None) -> List[Dict[str, Any]]:
    """Extract formatted trade activity records (newest first) from TradeHistory DataFrame.

    Dates are emitted as ISO `YYYY-MM-DD` so the client can filter by quarter/year.
    """
    # Outside the `try`, so the broad except that keeps the blotter from taking the whole
    # response down keeps its exact shape.
    with span("trades.activities", **{"activities.rows": len(df)}):
        return _trade_activities(df, limit)


def _trade_activities(df: pd.DataFrame, limit: Optional[int]) -> List[Dict[str, Any]]:
    try:
        df_copy = df.copy()
        if 'TextDate' in df_copy.columns:
            df_copy['ParsedDate'] = pd.to_datetime(df_copy['TextDate'], errors='coerce', dayfirst=True)
            df_copy = df_copy.sort_values(by='ParsedDate', ascending=False)
        if limit is not None:
            df_copy = df_copy.head(limit)

        ticker_map = load_ticker_mappings()
        activities: List[Dict[str, Any]] = []
        for _, row in df_copy.iterrows():
            direction = str(row.get('Direction', '')).upper()
            qty = float(row.get('Quantity', 0)) if pd.notnull(row.get('Quantity')) else 0.0
            act = 'BUY' if direction == 'BUY' or qty > 0 else 'SELL'
            cost = row.get('Cost/Proceeds', 0.0)
            parsed = row.get('ParsedDate')
            market = str(row.get('Market', ''))
            # The statement's own `Activity` column is the only thing that says a row was a
            # corporate action rather than an order the user placed -- 44 of this account's 339
            # rows are. `activity` deliberately stays BUY/SELL: a corp-action sell is still a
            # disposal, and the side filter, the cost-basis sum and the inspector chart all key
            # on it, so the distinction is carried alongside instead of overwriting it.
            is_corporate_action = str(row.get('Activity', '')).strip().upper() == CORPORATE_ACTION
            activities.append({
                'qty': abs(qty),
                'fill': normalise_fill_price(
                    row.get('Price'), qty, row.get('Consideration'), row.get('Currency')
                ),
                'value': f"£{abs(cost):,.2f}" if pd.notnull(cost) else "",
                'date': parsed.strftime('%Y-%m-%d') if pd.notnull(parsed) else str(row.get('TextDate', '')),
                'time': str(row.get('Time', '')),
                'activity': act,
                'is_corporate_action': is_corporate_action,
                'market': market,
                'ticker': resolve_ticker(market, ticker_map),
            })
        return activities
    except Exception:
        logger.exception("Could not build the trade activity list; the blotter will be empty")
        return []

def get_or_load_trade_df(user_id: str) -> Tuple[Optional[pd.DataFrame], Optional[str]]:
    """Get active trade df from `TradesStore` or autoload the latest from `STATEMENTS_DIR`."""
    return _load_trade_df(user_id, finder=find_latest_download_files)

@router.post("/upload")
async def upload_files(files: List[UploadFile] = File(...), user: dict = Depends(get_current_user)):
    user_id = user.get("sub", "default")
    results = {"trade_files": [], "transaction_files": [], "errors": []}
    _store.set_manual_upload(user_id, True)

    uploaded_trade = False
    uploaded_transaction = False

    for f in files:
        contents = await f.read()
        try:
            df = pd.read_csv(io.BytesIO(contents))
            if f.filename.startswith("Trade") or "Market" in df.columns:
                _store.save_trade(user_id, df, f.filename, raw_csv=contents)
                results["trade_files"].append(f.filename)
                uploaded_trade = True
            elif f.filename.startswith("Transaction") or "PL Amount" in df.columns:
                _store.save_transaction(user_id, df, f.filename, raw_csv=contents)
                results["transaction_files"].append(f.filename)
                uploaded_transaction = True
        except Exception as e:
            logger.warning("Uploaded file %s could not be parsed: %s", f.filename, e)
            results["errors"].append(f"Failed to parse {f.filename}: {str(e)}")

    # If user explicitly uploaded only transaction files, clear old trade memory to trigger Scenario B
    if uploaded_transaction and not uploaded_trade:
        _store.clear_trade(user_id)

    trade_df, _ = _store.get_trade(user_id)
    results["missing_trade_history"] = (trade_df is None) and _store.has_transaction(user_id)

    if trade_df is not None and "Market" in trade_df.columns:
        results["unresolved_symbols"] = find_unresolved_symbols(trade_df["Market"].tolist())
    else:
        results["unresolved_symbols"] = []

    logger.info(
        "Statement upload: %d trade file(s), %d transaction file(s), %d error(s), %d unresolved symbol(s)",
        len(results["trade_files"]),
        len(results["transaction_files"]),
        len(results["errors"]),
        len(results["unresolved_symbols"]),
        extra={"event": "trades.uploaded"},
    )
    return results

@router.get("/summary", response_model=PortfolioSummary)
def get_portfolio_summary(user: dict = Depends(get_current_user)):
    user_id = user.get("sub", "default")
    df, filename = get_or_load_trade_df(user_id)
    trans_df, trans_filename = _store.get_transaction(user_id)
    has_trans = trans_df is not None
    missing_trade = (df is None) and has_trans

    if df is None:
        # Fallback empty summary
        return {
            "total_market_value_gbp": 0.0,
            "total_invested_cash": 0.0,
            "total_pnl_gbp": 0.0,
            "currency_allocation": {"usd_gbp": 0.0, "eur_gbp": 0.0, "gbp": 0.0, "total_gbp": 0.0},
            "positions": [],
            "source_file": None,
            "transaction_file": trans_filename,
            "trade_activities": [],
            "missing_trade_history": missing_trade,
            "data_quality": empty_data_quality(),
            # The cash ledger stands on its own: a transaction statement with no trade history
            # still yields a balance.
            "cash_balance": derive_cash_balance(trans_df),
        }

    res = calculate_positions_from_df(df)
    res["source_file"] = filename
    res["transaction_file"] = trans_filename
    res["trade_activities"] = extract_trade_activities(df)
    res["missing_trade_history"] = False
    res["cash_balance"] = derive_cash_balance(trans_df)
    log_data_quality(logger, "trades.summary", res.get("data_quality") or {})
    return res

def get_or_load_transaction_df(user_id: str) -> Tuple[Optional[pd.DataFrame], Optional[str]]:
    """Get the active transaction statement from `TradesStore` or autoload from `STATEMENTS_DIR`."""
    return _load_transaction_df(user_id, finder=find_latest_download_files)

@router.get("/waterfall", response_model=List[CashflowItem])
def get_cashflow_waterfall(user: dict = Depends(get_current_user)):
    df, _ = get_or_load_transaction_df(user.get("sub", "default"))
    if df is None:
        return []
    return calculate_cashflow_waterfall(df)

@router.post("/reset")
def reset_portfolio(user: dict = Depends(get_current_user)):
    """Reset loaded files and re-scan for latest files from ~/Downloads."""
    user_id = user.get("sub", "default")
    _store.reset(user_id)
    logger.info("Loaded statements reset", extra={"event": "trades.reset"})
    return {"status": "reset", "user_id": user_id}

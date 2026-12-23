"""Statement loading and persistence service for portfolio-api (P6).

Replaces the process-local dicts that lived in `api/v1/trades.py` and removes the
router-to-router import where `api/v1/portfolio.py` imported `api/v1/trades.py`.
"""
import glob
import logging
import os
import re
from datetime import datetime
from typing import List, Optional, Tuple

import pandas as pd

from backend.app.core.config import settings
from backend.app.core.tracing import record_cache_hit, record_cache_miss, span
from backend.app.stores.trades import TradesStore

logger = logging.getLogger(__name__)

_store = TradesStore()

_IG_ACCOUNT_RE = re.compile(r"(?:Trade|Transaction)History-([A-Za-z0-9]+)-", re.IGNORECASE)


def extract_account_id(filename: Optional[str]) -> Optional[str]:
    """Extract the IG broker account id (e.g. 'QX2B3') from a statement filename."""
    if not filename:
        return None
    m = _IG_ACCOUNT_RE.search(os.path.basename(filename))
    return m.group(1).upper() if m else None


def get_trades_store() -> TradesStore:
    return _store


def parse_file_date(filepath: str) -> datetime:
    """Extract date from filename (e.g. DD-MM-YYYY) or fallback to file modification time."""
    filename = os.path.basename(filepath)
    matches = re.findall(r"\((\d{2}-\d{2}-\d{4})\)", filename)
    if matches:
        try:
            return datetime.strptime(matches[-1], "%d-%m-%Y")
        except ValueError:
            pass
    try:
        return datetime.fromtimestamp(os.path.getmtime(filepath))
    except Exception:
        return datetime.min


def find_latest_download_files() -> Tuple[Optional[str], Optional[str]]:
    """Search `settings.STATEMENTS_DIR` for Tr*.csv files and select the latest pair."""
    with span("trades.scan_downloads") as active:
        downloads_dir = os.path.expanduser(settings.STATEMENTS_DIR)
        if not os.path.isdir(downloads_dir):
            active.set_attribute("scan.candidates", 0)
            return None, None

        patterns = ["Trade*.csv", "Transaction*.csv", "Tr*.csv"]
        found_files = set()
        for pattern in patterns:
            found_files.update(glob.glob(os.path.join(downloads_dir, pattern)))

        trade_candidates: List[Tuple[datetime, str]] = []
        trans_candidates: List[Tuple[datetime, str]] = []
        generic_candidates: List[Tuple[datetime, str]] = []

        for f in found_files:
            basename = os.path.basename(f)
            dt = parse_file_date(f)
            if basename.startswith("Trade"):
                trade_candidates.append((dt, f))
            elif basename.startswith("Transaction"):
                trans_candidates.append((dt, f))
            else:
                generic_candidates.append((dt, f))

        trade_candidates.sort(key=lambda x: x[0], reverse=True)
        trans_candidates.sort(key=lambda x: x[0], reverse=True)
        generic_candidates.sort(key=lambda x: x[0], reverse=True)

        latest_trade = trade_candidates[0][1] if trade_candidates else None
        latest_trans = trans_candidates[0][1] if trans_candidates else None

        if not latest_trade and generic_candidates:
            latest_trade = generic_candidates[0][1]
        if not latest_trans and len(generic_candidates) > 1:
            latest_trans = generic_candidates[1][1]

        active.set_attribute("scan.candidates", len(found_files))
        active.set_attribute("scan.found_trade", latest_trade is not None)
        active.set_attribute("scan.found_transaction", latest_trans is not None)
        return latest_trade, latest_trans


def get_or_load_trade_df(
    user_id: str,
    *,
    finder=find_latest_download_files,
) -> Tuple[Optional[pd.DataFrame], Optional[str]]:
    """Get active trade df from `TradesStore` or autoload the latest from `STATEMENTS_DIR`."""
    with span("trades.load_statement", **{"statement.kind": "trade"}) as active:
        df, filename = _store.get_trade(user_id)
        if df is not None:
            record_cache_hit("trade_df")
            return df, filename

        if _store.is_manual_upload(user_id) and _store.has_transaction(user_id):
            return None, None

        record_cache_miss("trade_df")
        latest_trade, latest_trans = finder()
        if latest_trade and os.path.exists(latest_trade):
            try:
                with open(latest_trade, "rb") as f:
                    raw_trade = f.read()
                loaded_df = pd.read_csv(latest_trade)
                active.set_attribute("statement.rows", len(loaded_df))
                active.set_attribute("statement.columns", len(loaded_df.columns))
                _store.save_trade(user_id, loaded_df, os.path.basename(latest_trade), raw_csv=raw_trade)

                if latest_trans and os.path.exists(latest_trans) and not _store.has_transaction(user_id):
                    try:
                        with open(latest_trans, "rb") as f:
                            raw_trans = f.read()
                        _store.save_transaction(
                            user_id,
                            pd.read_csv(latest_trans),
                            os.path.basename(latest_trans),
                            raw_csv=raw_trans,
                        )
                    except Exception as e:
                        logger.warning(
                            "Could not autoload transaction statement %s: %s",
                            os.path.basename(latest_trans),
                            e,
                        )
                logger.info(
                    "Autoloaded trade statement %s from ~/Downloads",
                    os.path.basename(latest_trade),
                )
                return loaded_df, os.path.basename(latest_trade)
            except Exception as e:
                active.set_attribute("statement.parse_failed", True)
                logger.warning(
                    "Could not autoload trade statement %s: %s",
                    os.path.basename(latest_trade),
                    e,
                )
        return None, None


def get_or_load_transaction_df(
    user_id: str,
    *,
    finder=find_latest_download_files,
) -> Tuple[Optional[pd.DataFrame], Optional[str]]:
    """Get active transaction statement from `TradesStore` or autoload from `STATEMENTS_DIR`."""
    with span("trades.load_statement", **{"statement.kind": "transaction"}) as active:
        df, filename = _store.get_transaction(user_id)
        if df is not None:
            record_cache_hit("transaction_df")
            return df, filename

        if _store.is_manual_upload(user_id):
            return None, None

        record_cache_miss("transaction_df")
        _, latest_trans = finder()
        if latest_trans and os.path.exists(latest_trans):
            try:
                with open(latest_trans, "rb") as f:
                    raw_trans = f.read()
                df = pd.read_csv(latest_trans)
                active.set_attribute("statement.rows", len(df))
                active.set_attribute("statement.columns", len(df.columns))
                _store.save_transaction(
                    user_id, df, os.path.basename(latest_trans), raw_csv=raw_trans
                )
                return df, os.path.basename(latest_trans)
            except Exception as e:
                active.set_attribute("statement.parse_failed", True)
                logger.warning(
                    "Could not autoload transaction statement %s: %s",
                    os.path.basename(latest_trans),
                    e,
                )
        return None, None

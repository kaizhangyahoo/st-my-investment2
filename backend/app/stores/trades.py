"""Per-user statement store, owned by portfolio-api (P6).

Holds the active IG trade and transaction DataFrames (plus filenames and the manual-upload
flag) behind a store interface. When `settings.TRADES_STATE_DIR` is unset, state lives in
memory (local dev, unit tests, or single-replica Compose). When `TRADES_STATE_DIR` is set,
each user's raw CSVs and `meta.json` are written atomically under `<dir>/<user_hash>/`, and
the in-process DataFrame cache is keyed by `meta.json`'s `updated_at` so multiple replicas
sharing a volume see each other's uploads.
"""
import hashlib
import io
import json
import logging
import os
import shutil
import tempfile
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple

import pandas as pd

from backend.app.core.config import settings
from backend.app.core.json_store import write_json_atomically

logger = logging.getLogger(__name__)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _user_hash(user_id: str) -> str:
    return hashlib.sha256(user_id.encode("utf-8")).hexdigest()[:16]


def _write_bytes_atomically(path: str, data: bytes, *, prefix: str) -> None:
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=prefix, suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    except OSError:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


class TradesStore:
    def __init__(self) -> None:
        # In-memory state (used directly when TRADES_STATE_DIR is unset, and as an
        # `updated_at`-keyed DataFrame cache when persisted on disk).
        self._trade_df: Dict[str, pd.DataFrame] = {}
        self._trade_filename: Dict[str, str] = {}
        self._transaction_df: Dict[str, pd.DataFrame] = {}
        self._transaction_filename: Dict[str, str] = {}
        self._manual_upload: Dict[str, bool] = {}
        self._versions: Dict[str, str] = {}

    @property
    def state_dir(self) -> Optional[str]:
        raw = (settings.TRADES_STATE_DIR or "").strip()
        return os.path.expanduser(raw) if raw else None

    def _user_dir(self, user_id: str) -> Optional[str]:
        root = self.state_dir
        return os.path.join(root, _user_hash(user_id)) if root else None

    def _read_meta(self, user_dir: str) -> Dict[str, Any]:
        meta_path = os.path.join(user_dir, "meta.json")
        if not os.path.exists(meta_path):
            return {}
        try:
            with open(meta_path, "r") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError) as e:
            logger.warning("Could not read trades metadata %s: %s", meta_path, e)
            return {}

    def _write_meta(self, user_dir: str, meta: Dict[str, Any]) -> str:
        os.makedirs(user_dir, exist_ok=True)
        version = _now_iso()
        meta["updated_at"] = version
        write_json_atomically(os.path.join(user_dir, "meta.json"), meta, prefix=".trades_meta_")
        return version

    def _sync_from_disk(self, user_id: str) -> None:
        user_dir = self._user_dir(user_id)
        if not user_dir:
            return
        meta = self._read_meta(user_dir)
        version = meta.get("updated_at")
        if not version:
            self._evict_memory(user_id)
            return
        if self._versions.get(user_id) == version:
            return

        self._evict_memory(user_id)
        self._manual_upload[user_id] = bool(meta.get("manual_upload", False))

        trade_path = os.path.join(user_dir, "trade.csv")
        if meta.get("trade_filename") and os.path.exists(trade_path):
            self._trade_df[user_id] = pd.read_csv(trade_path)
            self._trade_filename[user_id] = meta["trade_filename"]

        trans_path = os.path.join(user_dir, "transaction.csv")
        if meta.get("transaction_filename") and os.path.exists(trans_path):
            self._transaction_df[user_id] = pd.read_csv(trans_path)
            self._transaction_filename[user_id] = meta["transaction_filename"]

        self._versions[user_id] = version

    def _evict_memory(self, user_id: str) -> None:
        self._trade_df.pop(user_id, None)
        self._trade_filename.pop(user_id, None)
        self._transaction_df.pop(user_id, None)
        self._transaction_filename.pop(user_id, None)
        self._manual_upload.pop(user_id, None)
        self._versions.pop(user_id, None)

    def get_trade(self, user_id: str) -> Tuple[Optional[pd.DataFrame], Optional[str]]:
        self._sync_from_disk(user_id)
        return self._trade_df.get(user_id), self._trade_filename.get(user_id)

    def get_transaction(self, user_id: str) -> Tuple[Optional[pd.DataFrame], Optional[str]]:
        self._sync_from_disk(user_id)
        return self._transaction_df.get(user_id), self._transaction_filename.get(user_id)

    def has_transaction(self, user_id: str) -> bool:
        self._sync_from_disk(user_id)
        return user_id in self._transaction_df

    def is_manual_upload(self, user_id: str) -> bool:
        self._sync_from_disk(user_id)
        return bool(self._manual_upload.get(user_id, False))

    def set_manual_upload(self, user_id: str, value: bool) -> None:
        self._manual_upload[user_id] = value
        user_dir = self._user_dir(user_id)
        if not user_dir:
            return
        meta = self._read_meta(user_dir)
        meta["manual_upload"] = value
        self._versions[user_id] = self._write_meta(user_dir, meta)

    def save_trade(
        self,
        user_id: str,
        df: pd.DataFrame,
        filename: str,
        raw_csv: Optional[bytes] = None,
    ) -> None:
        self._trade_df[user_id] = df
        self._trade_filename[user_id] = filename
        user_dir = self._user_dir(user_id)
        if not user_dir:
            return
        payload = raw_csv if raw_csv is not None else df.to_csv(index=False).encode("utf-8")
        _write_bytes_atomically(os.path.join(user_dir, "trade.csv"), payload, prefix=".trade_")
        meta = self._read_meta(user_dir)
        meta["trade_filename"] = filename
        self._versions[user_id] = self._write_meta(user_dir, meta)

    def save_transaction(
        self,
        user_id: str,
        df: pd.DataFrame,
        filename: str,
        raw_csv: Optional[bytes] = None,
    ) -> None:
        self._transaction_df[user_id] = df
        self._transaction_filename[user_id] = filename
        user_dir = self._user_dir(user_id)
        if not user_dir:
            return
        payload = raw_csv if raw_csv is not None else df.to_csv(index=False).encode("utf-8")
        _write_bytes_atomically(
            os.path.join(user_dir, "transaction.csv"), payload, prefix=".transaction_"
        )
        meta = self._read_meta(user_dir)
        meta["transaction_filename"] = filename
        self._versions[user_id] = self._write_meta(user_dir, meta)

    def clear_trade(self, user_id: str) -> None:
        self._trade_df.pop(user_id, None)
        self._trade_filename.pop(user_id, None)
        user_dir = self._user_dir(user_id)
        if not user_dir:
            return
        trade_path = os.path.join(user_dir, "trade.csv")
        if os.path.exists(trade_path):
            os.unlink(trade_path)
        meta = self._read_meta(user_dir)
        meta.pop("trade_filename", None)
        self._versions[user_id] = self._write_meta(user_dir, meta)

    def reset(self, user_id: str) -> None:
        self._evict_memory(user_id)
        user_dir = self._user_dir(user_id)
        if user_dir and os.path.isdir(user_dir):
            shutil.rmtree(user_dir, ignore_errors=True)

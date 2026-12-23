"""SQLite event, transaction, and independent audit storage for ResilienceBank.

All records are synthetic demonstration data. The store is thread-safe and
supports deterministic offline reset so a presenter can always return to a
clean baseline without external services.
"""

from __future__ import annotations

import json
import math
import os
import sqlite3
import threading
import time
from typing import Any


class ResilienceStore:
    """Thread-safe SQLite backing store for synthetic bank telemetry."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        if db_path != ":memory:":
            parent = os.path.dirname(os.path.abspath(db_path))
            if parent:
                os.makedirs(parent, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            cur = self._conn.cursor()
            cur.executescript(
                """
                CREATE TABLE IF NOT EXISTS transactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts REAL NOT NULL,
                    customer_key TEXT NOT NULL,
                    tier TEXT NOT NULL,
                    balance_bucket TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    amount REAL NOT NULL,
                    mode TEXT NOT NULL,
                    duration_ms INTEGER NOT NULL,
                    outcome TEXT NOT NULL,
                    reason TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts REAL NOT NULL,
                    service TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    customer_key TEXT NOT NULL,
                    tier TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    detail_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts REAL NOT NULL,
                    service TEXT NOT NULL,
                    customer_key TEXT NOT NULL,
                    tier TEXT NOT NULL,
                    action TEXT NOT NULL,
                    details TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_tx_ts ON transactions(ts);
                CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts);
                CREATE INDEX IF NOT EXISTS idx_events_service ON events(service);
                CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit_log(ts);
                """
            )
            self._conn.commit()

    def close(self) -> None:
        """Close the underlying SQLite connection."""
        with self._lock:
            self._conn.close()

    def reset(self) -> None:
        """Clear all synthetic tables for a deterministic offline demo reset."""
        with self._lock:
            cur = self._conn.cursor()
            cur.executescript(
                """
                DELETE FROM transactions;
                DELETE FROM events;
                DELETE FROM audit_log;
                """
            )
            self._conn.commit()

    def record_transaction(
        self,
        *,
        customer_key: str,
        tier: str,
        balance_bucket: str,
        kind: str,
        amount: float,
        mode: str,
        duration_ms: int,
        outcome: str,
        reason: str,
        ts: float | None = None,
    ) -> int:
        """Insert one synthetic transaction record."""
        now = time.time() if ts is None else ts
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO transactions
                    (ts, customer_key, tier, balance_bucket, kind, amount,
                     mode, duration_ms, outcome, reason)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    now,
                    customer_key,
                    tier,
                    balance_bucket,
                    kind,
                    round(amount, 2),
                    mode,
                    int(duration_ms),
                    outcome,
                    reason,
                ),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def record_event(
        self,
        *,
        service: str,
        event_type: str,
        severity: str,
        customer_key: str,
        tier: str,
        mode: str,
        summary: str,
        detail: dict[str, Any] | None = None,
        ts: float | None = None,
    ) -> int:
        """Insert one synthetic activity feed event."""
        now = time.time() if ts is None else ts
        payload = json.dumps(detail or {}, separators=(",", ":"))
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO events
                    (ts, service, event_type, severity, customer_key, tier,
                     mode, summary, detail_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    now,
                    service,
                    event_type,
                    severity,
                    customer_key,
                    tier,
                    mode,
                    summary,
                    payload,
                ),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def record_audit(
        self,
        *,
        service: str,
        customer_key: str,
        tier: str,
        action: str,
        details: str,
        ts: float | None = None,
    ) -> int:
        """Write an essential audit entry directly to audit_log (never gated)."""
        now = time.time() if ts is None else ts
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO audit_log
                    (ts, service, customer_key, tier, action, details)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (now, service, customer_key, tier, action, details),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def recent_events(
        self,
        *,
        limit: int = 80,
        service: str | None = None,
        cohort: str | None = None,
    ) -> list[dict[str, Any]]:
        """Return newest activity events with optional service and cohort filters."""
        clauses: list[str] = []
        params: list[Any] = []
        if service and service.upper() != "ALL":
            clauses.append("service = ?")
            params.append(service.upper())
        if cohort == "elevated":
            clauses.append("tier IN ('large', 'vip')")
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT id, ts, service, event_type, severity, customer_key, tier,
                   mode, summary, detail_json
            FROM events
            {where}
            ORDER BY id DESC
            LIMIT ?
        """
        params.append(int(limit))
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        result: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            item["detail"] = json.loads(item.pop("detail_json") or "{}")
            result.append(item)
        return result

    def recent_transactions(self, limit: int = 30) -> list[dict[str, Any]]:
        """Return newest synthetic transactions."""
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT id, ts, customer_key, tier, balance_bucket, kind,
                       amount, mode, duration_ms, outcome, reason
                FROM transactions
                ORDER BY id DESC
                LIMIT ?
                """,
                (int(limit),),
            ).fetchall()
        return [dict(r) for r in rows]

    def audit_count(self) -> int:
        """Return total entries written to the independent audit_log table."""
        with self._lock:
            row = self._conn.execute("SELECT COUNT(*) AS c FROM audit_log").fetchone()
            return int(row["c"]) if row else 0

    def compute_metrics(self, window_seconds: float = 60.0) -> dict[str, Any]:
        """Compute rolling dashboard health metrics over the trailing window."""
        cutoff = time.time() - window_seconds
        with self._lock:
            tx_rows = self._conn.execute(
                """
                SELECT kind, duration_ms, outcome
                FROM transactions
                WHERE ts >= ?
                """,
                (cutoff,),
            ).fetchall()
            ev_rows = self._conn.execute(
                """
                SELECT service, event_type, severity, mode
                FROM events
                WHERE ts >= ?
                """,
                (cutoff,),
            ).fetchall()
            total_audit = self._conn.execute(
                "SELECT COUNT(*) AS c FROM audit_log"
            ).fetchone()["c"]

        tx_count = len(tx_rows)
        if tx_count:
            completed = sum(1 for r in tx_rows if r["outcome"] == "completed")
            restricted = sum(
                1
                for r in tx_rows
                if r["outcome"] in ("verified", "pending_approval", "restricted")
            )
            errors = sum(1 for r in tx_rows if r["outcome"] == "error")
            durations = sorted(int(r["duration_ms"]) for r in tx_rows)
            p95_idx = max(0, math.ceil(0.95 * len(durations)) - 1)
            p95_ms = durations[p95_idx]
            success_rate = round(100.0 * (completed + restricted) / tx_count, 1)
            error_rate = round(100.0 * errors / tx_count, 1)
            restricted_pct = round(100.0 * restricted / tx_count, 1)
        else:
            p95_ms = 0
            success_rate = 100.0
            error_rate = 0.0
            restricted_pct = 0.0

        # Balance lookups never fail, so they would hide failing transfers.
        transfers = [r for r in tx_rows if r["kind"] == "transfer"]
        failed = sum(1 for r in transfers if r["outcome"] == "error")
        transfer_error_rate = round(100.0 * failed / len(transfers), 1) if transfers else 0.0

        ai_ok = sum(1 for r in ev_rows if r["event_type"] == "ai_analysis_completed")
        ai_fail = sum(1 for r in ev_rows if r["event_type"] == "ai_analysis_failed")
        ai_total = ai_ok + ai_fail
        ai_success_rate = round(100.0 * ai_ok / ai_total, 1) if ai_total else 100.0

        # Share of logons that AUTH challenged with step-up MFA or re-authentication.
        logons = [r for r in ev_rows if r["event_type"] == "auth_logon"]
        challenged = sum(1 for r in logons if r["mode"] != "normal")
        mfa_challenge_pct = round(100.0 * challenged / len(logons), 1) if logons else 0.0

        per_service_counts: dict[str, int] = {}
        for r in ev_rows:
            svc = r["service"]
            per_service_counts[svc] = per_service_counts.get(svc, 0) + 1

        return {
            "windowSeconds": int(window_seconds),
            "txCount": tx_count,
            "txSuccessRate": success_rate,
            "p95LatencyMs": p95_ms,
            "errorRate": error_rate,
            "transferCount": len(transfers),
            "transferErrorRate": transfer_error_rate,
            "aiSuccessRate": ai_success_rate,
            "restrictedPct": restricted_pct,
            "mfaChallengePct": mfa_challenge_pct,
            "auditTotal": int(total_audit),
            "perServiceWindowCounts": per_service_counts,
        }

    def recovery_summary(
        self,
        *,
        incident_started_at: float | None,
        incident_ended_at: float | None,
        baseline_error_rate: float | None,
        stages_completed: list[str],
    ) -> dict[str, Any]:
        """Compute a measured incident & recovery summary directly from SQLite."""
        if incident_started_at is None:
            return {
                "available": False,
                "message": "No incident has been recorded since the last reset.",
            }
        end_ts = incident_ended_at or time.time()
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT outcome, mode, duration_ms
                FROM transactions
                WHERE ts >= ? AND ts <= ?
                """,
                (incident_started_at, end_ts),
            ).fetchall()
            audit_rows = self._conn.execute(
                """
                SELECT COUNT(*) AS c
                FROM audit_log
                WHERE ts >= ? AND ts <= ?
                """,
                (incident_started_at, end_ts),
            ).fetchone()

        total = len(rows)
        preserved = sum(
            1 for r in rows if r["outcome"] in ("completed", "verified", "pending_approval", "restricted")
        )
        restricted = sum(
            1 for r in rows if r["outcome"] in ("verified", "pending_approval", "restricted")
        )
        blocked = sum(1 for r in rows if r["outcome"] == "disabled")
        errors = sum(1 for r in rows if r["outcome"] == "error")
        incident_err_rate = round(100.0 * errors / total, 1) if total else 0.0
        err_delta = (
            round(incident_err_rate - baseline_error_rate, 1)
            if baseline_error_rate is not None
            else 0.0
        )

        return {
            "available": True,
            "incidentDurationSec": round(max(0.0, end_ts - incident_started_at), 1),
            "transactionsTotal": total,
            "transactionsPreserved": preserved,
            "transactionsRestricted": restricted,
            "transactionsBlocked": blocked,
            "incidentErrorRate": incident_err_rate,
            "baselineErrorRate": baseline_error_rate if baseline_error_rate is not None else 0.0,
            "errorRateDelta": err_delta,
            "auditEntriesDuringIncident": int(audit_rows["c"]) if audit_rows else 0,
            "recoveryStagesCompleted": list(stages_completed),
        }

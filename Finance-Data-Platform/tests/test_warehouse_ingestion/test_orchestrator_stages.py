import sys
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.ingestion.pipeline.broker_state import ensure_broker
from services.ingestion.pipeline.config import OrchestratorConfig, RunSummary
from services.ingestion.pipeline.orchestrator import _run_broker_stages


def _complete_stage2(conn, config, logger, registrar, broker_code, summary) -> None:
    conn.execute(
        """
        UPDATE broker_sync_state
        SET stage2_completed_at = '2026-01-01T00:00:00+00:00'
        WHERE registrar = ? AND broker_code = ?
        """,
        (registrar, broker_code),
    )
    conn.commit()


class TestOrchestratorStages(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.conn = sqlite3.connect(Path(self.tmp.name) / "warehouse.db")
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(
            """
            CREATE TABLE brokers (
                registrar TEXT NOT NULL,
                broker_code TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                PRIMARY KEY (registrar, broker_code)
            );
            CREATE TABLE broker_sync_state (
                registrar TEXT NOT NULL,
                broker_code TEXT NOT NULL,
                stage2_completed_at TEXT,
                investor_last_to_date TEXT,
                transaction_last_to_date TEXT,
                investor_last_message_id TEXT,
                transaction_last_message_id TEXT,
                aum_last_to_date TEXT,
                aum_last_message_id TEXT,
                updated_at TEXT NOT NULL DEFAULT (datetime('now')),
                PRIMARY KEY (registrar, broker_code)
            );
            """
        )
        ensure_broker(self.conn, "CAMS", "ARN-A")
        self.config = OrchestratorConfig()
        self.logger = MagicMock()
        self.summary = RunSummary()

    def tearDown(self) -> None:
        self.conn.close()
        self.tmp.cleanup()

    @patch("services.ingestion.pipeline.orchestrator.run_stage3_broker")
    @patch("services.ingestion.pipeline.orchestrator.run_stage2_broker")
    def test_full_auto_runs_stage2_then_stage3(self, mock_stage2, mock_stage3) -> None:
        mock_stage2.side_effect = _complete_stage2

        _run_broker_stages(
            self.conn,
            self.config,
            self.logger,
            self.summary,
            "CAMS",
            "ARN-A",
            None,
        )

        mock_stage2.assert_called_once()
        mock_stage3.assert_called_once()

    @patch("services.ingestion.pipeline.orchestrator.run_stage3_broker")
    @patch("services.ingestion.pipeline.orchestrator.run_stage2_broker")
    def test_full_auto_onboarded_runs_stage3_only(self, mock_stage2, mock_stage3) -> None:
        self.conn.execute(
            """
            UPDATE broker_sync_state
            SET stage2_completed_at = '2026-01-01T00:00:00+00:00'
            WHERE registrar = 'CAMS' AND broker_code = 'ARN-A'
            """
        )
        self.conn.commit()

        _run_broker_stages(
            self.conn,
            self.config,
            self.logger,
            self.summary,
            "CAMS",
            "ARN-A",
            None,
        )

        mock_stage2.assert_not_called()
        mock_stage3.assert_called_once()

    @patch("services.ingestion.pipeline.orchestrator.run_stage3_broker")
    @patch("services.ingestion.pipeline.orchestrator.run_stage2_broker")
    def test_explicit_stages_2_then_3(self, mock_stage2, mock_stage3) -> None:
        mock_stage2.side_effect = _complete_stage2

        _run_broker_stages(
            self.conn,
            self.config,
            self.logger,
            self.summary,
            "CAMS",
            "ARN-A",
            (2, 3),
        )

        mock_stage2.assert_called_once()
        mock_stage3.assert_called_once()

    @patch("services.ingestion.pipeline.orchestrator.run_stage3_broker")
    @patch("services.ingestion.pipeline.orchestrator.run_stage2_broker")
    def test_explicit_stage3_without_onboarding_warns(self, mock_stage2, mock_stage3) -> None:
        _run_broker_stages(
            self.conn,
            self.config,
            self.logger,
            self.summary,
            "CAMS",
            "ARN-A",
            (3,),
        )

        mock_stage2.assert_not_called()
        mock_stage3.assert_not_called()
        self.logger.warn.assert_called_once()
        self.assertIn("Skipping stage 3", self.logger.warn.call_args[0][0])

    @patch("services.ingestion.pipeline.orchestrator.run_stage3_broker")
    @patch("services.ingestion.pipeline.orchestrator.run_stage2_broker")
    def test_explicit_stage2_only(self, mock_stage2, mock_stage3) -> None:
        _run_broker_stages(
            self.conn,
            self.config,
            self.logger,
            self.summary,
            "CAMS",
            "ARN-A",
            (2,),
        )

        mock_stage2.assert_called_once()
        mock_stage3.assert_not_called()


if __name__ == "__main__":
    unittest.main()

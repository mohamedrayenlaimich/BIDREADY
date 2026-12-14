from __future__ import annotations

import logging
import time

from app.config import get_settings
from app.database.session import get_session_factory
from app.intelligence.analysis_pipeline import claim_next_job, process_analysis_job
from app.storage.supabase_storage import SupabaseStorage

logger = logging.getLogger(__name__)
POLL_INTERVAL_SECONDS = 2


def run_worker() -> None:
    settings = get_settings()
    session_factory = get_session_factory()
    storage = SupabaseStorage()
    logger.info("Tender analysis worker started.")
    while True:
        job_id = claim_next_job(session_factory)
        if job_id is None:
            time.sleep(POLL_INTERVAL_SECONDS)
            continue
        process_analysis_job(
            job_id,
            storage,
            settings=settings,
            session_factory=session_factory,
        )


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    run_worker()

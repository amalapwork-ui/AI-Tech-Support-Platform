"""AppConfig that pre-warms the fastembed ONNX embedding model at Django startup.

Without this, the first HTTP request to ChatView/AISuggestView blocks while
the model loads. By loading the model eagerly in a daemon background thread,
it is ready by the time the first real request arrives (< 30 s cold start
using fastembed/ONNX — no PyTorch DLL scanning).
"""
import logging
import threading

from django.apps import AppConfig

logger = logging.getLogger(__name__)


def _prewarm():
    """Load the SentenceTransformer model and FAISS index in the background."""
    try:
        import rag_service  # noqa: F401 — import triggers module-level setup
        logger.info("[STARTUP] Pre-warming fastembed ONNX model (all-MiniLM-L6-v2)...")
        rag_service.get_model()
        logger.info("[STARTUP] fastembed model pre-warm complete.")
        rag_service.get_index()
        logger.info("[STARTUP] FAISS index pre-warm complete.")
    except Exception as exc:
        # Non-fatal: the lazy-load fallback in rag_service still works.
        logger.warning(f"[STARTUP] Pre-warm failed (non-fatal): {exc}")


class ApiConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "api"

    def ready(self):
        """Called once by Django after all apps are loaded.

        Spawning a daemon thread means the process exits cleanly even if the
        thread is still running (e.g. during tests or quick restarts).
        We guard against running inside management commands that don't serve
        HTTP traffic (migrate, shell, collectstatic, …) so those stay fast.
        """
        import sys

        # Skip pre-warming for management commands that don't serve requests.
        skipped_commands = {
            "migrate", "makemigrations", "collectstatic", "shell",
            "createsuperuser", "test", "check", "showmigrations",
        }
        argv = sys.argv
        if len(argv) >= 2 and argv[1] in skipped_commands:
            return

        t = threading.Thread(target=_prewarm, name="rag-prewarm", daemon=True)
        t.start()

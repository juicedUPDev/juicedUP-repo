import os
from functools import lru_cache
from typing import Any, Dict, List, Optional


@lru_cache(maxsize=1)
def _init_firebase():
    """Initialize Firebase Admin SDK lazily on first use.

    Importing firebase_admin is expensive; deferring it keeps catalog
    page cold starts from paying for Firestore they never touch.
    """
    try:
        import firebase_admin
        from firebase_admin import credentials, firestore
    except ImportError:
        return None
    if firebase_admin._apps:
        return firestore.client()

    credentials_path = os.getenv("FIREBASE_CREDENTIALS_PATH")
    if credentials_path and os.path.isfile(credentials_path):
        try:
            cred = credentials.Certificate(credentials_path)
            firebase_admin.initialize_app(cred)
            return firestore.client()
        except Exception:
            return None

    # No credentials file configured: Firestore is off. Do NOT fall back
    # to application-default credentials here -- initialize_app() succeeds
    # lazily and every later operation then stalls on credential/metadata
    # lookups (observed 15-90s+ hangs on production lead intake, which
    # also delayed enterprise alerts). ADC is opt-in only.
    if os.getenv("FIREBASE_USE_ADC") == "1":
        try:
            firebase_admin.initialize_app()
            return firestore.client()
        except Exception:
            return None
    return None


# Backward-compatible handle; None until first use (tests may patch it).
db = None


def _get_db():
    return db if db is not None else _init_firebase()


class FirestoreService:
    """Thin service wrapper for Firestore collections used by the API."""

    def __init__(self, collection_name: str):
        if _get_db() is None:
            raise RuntimeError(
                "Firebase Firestore is not configured. Set FIREBASE_CREDENTIALS_PATH "
                "or provide application default credentials."
            )
        self.collection_name = collection_name

    @property
    def collection(self):
        return _get_db().collection(self.collection_name)

    def create(self, document_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        self.collection.document(document_id).set(payload)
        return self.get(document_id) or payload

    def get(self, document_id: str) -> Optional[Dict[str, Any]]:
        doc = self.collection.document(document_id).get()
        if not doc.exists:
            return None
        return doc.to_dict()

    def list(self, skip: int = 0, limit: int = 10) -> List[Dict[str, Any]]:
        from firebase_admin import firestore

        docs = (
            self.collection.order_by("created_at", direction=firestore.Query.DESCENDING)
            .offset(skip)
            .limit(limit)
            .stream()
        )
        return [doc.to_dict() for doc in docs]

    def count(self) -> int:
        if hasattr(self.collection, "count"):
            results = self.collection.count().get()
            if results and results[0]:
                return int(results[0][0].value)
            return 0
        return sum(1 for _ in self.collection.stream())

    def delete(self, document_id: str) -> None:
        self.collection.document(document_id).delete()


class FirebaseService:
    """Backward-compatible service entry point for older code paths."""

    @staticmethod
    def add_prompt(prompt_data):
        service = FirestoreService("prompts")
        prompt_id = str(prompt_data.get("id") or prompt_data.get("name") or "prompt")
        return service.create(prompt_id, prompt_data)

    @staticmethod
    def get_prompt(prompt_id):
        service = FirestoreService("prompts")
        return service.get(prompt_id)

    @staticmethod
    def track_cost(cost_data):
        service = FirestoreService("cost_tracking")
        cost_id = str(cost_data.get("id") or cost_data.get("name") or "cost")
        return service.create(cost_id, cost_data)

    @staticmethod
    def add_consultation(consultation_data):
        service = FirestoreService("consultations")
        consultation_id = str(consultation_data.get("id") or "consultation")
        return service.create(consultation_id, consultation_data)

    @staticmethod
    def get_consultation(consultation_id):
        service = FirestoreService("consultations")
        return service.get(consultation_id)

"""Index high-risk payment events into Elasticsearch for audit/search."""
 
from __future__ import annotations
 
import structlog
 
from shared.core.config import Settings
from shared.db.elasticsearch import ElasticClient
 
logger = structlog.get_logger(__name__)
 
 
class ElasticIndexer:
    """Index alerts + audit records into ES indices by service day."""
 
    PAYMENT_INDEX = "fintech-payments"
    AUDIT_INDEX = "fintech-audit"
 
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client: ElasticClient | None = None
 
    async def connect(self) -> None:
        self._client = ElasticClient(self._settings)
        await self._client.connect()
        await self._ensure_templates()
 
    async def index_payment(self, payment_id: str, document: dict) -> None:
        await self._client.index_document(self.PAYMENT_INDEX, id=payment_id, document=document)
 
    async def index_audit(self, audit_id: str, event: dict) -> None:
        await self._client.index_document(self.AUDIT_INDEX, id=audit_id, document=event)
 
    async def search_alerts(self, query: dict) -> list[dict]:
        return await self._client.search(self.PAYMENT_INDEX, query, size=50)
 
    async def _ensure_templates(self) -> None:
        # Lightweight templates so shards & replication are configurable
        templates = [
            (
                "fintech-payments-template",
                {
                    "index_patterns": [f"{self.PAYMENT_INDEX}*"],
                    "template": {
                        "settings": {"number_of_shards": 3, "number_of_replicas": 1},
                        "mappings": {
                            "properties": {
                                "order_id": {"type": "keyword"},
                                "customer_id": {"type": "keyword"},
                                "amount_cents": {"type": "long"},
                                "currency": {"type": "keyword"},
                                "risk_score": {"type": "short"},
                                "rule_hits": {"type": "keyword"},
                                "processed_at": {"type": "date"},
                            }
                        },
                    },
                },
            ),
        ]
        for name, tpl in templates:
            await self._client.ensure_index_template(name, tpl)
            logger.info("es_template_upserted", name=name)
 
 
 
 
 
 
 
 

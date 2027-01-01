#!/usr/bin/env python
"""
Register every Avro contract (contracts/avro/*.avsc) with the Confluent Schema
Registry.
 
Run it after the stack is up (`make up-infra`) via `make register-schemas`,
or point it at any registry via SCHEMA_REGISTRY_URL.
"""
 
from __future__ import annotations
 
from shared.core.config import Settings
from shared.core.logging import configure_logging, get_logger
from shared.kafka.schema_registry import (
    register_all_schemas,
    summarize_registration,
)
 
logger = get_logger(__name__)
 
 
def main() -> None:
    settings = Settings()
    configure_logging(settings)
    results = register_all_schemas(settings)
    summary = summarize_registration(results)
    logger.info("schema_registration_finished", **summary)
    if summary["failed"]:
        raise SystemExit(1)
 
 
if __name__ == "__main__":
    main()
 
 
 
 
 
import json
import logging
import time

from confluent_kafka import Consumer, KafkaError, Producer, TopicPartition
from prometheus_client import start_http_server

from triage_pipeline.agent import triage_ticket
from triage_pipeline.config import settings
from triage_pipeline.db import save_triage_result
from triage_pipeline.metrics import (
    DB_SAVE_DURATION,
    DLT_EVENTS,
    EVENTS_PROCESSED,
    TRIAGE_DURATION,
    TRIAGE_ERRORS,
    TRIAGE_RETRIES,
)
from triage_pipeline.models import SupportTicketEvent

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s — %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


def _send_to_dlt(producer: Producer, event: SupportTicketEvent, error: str):
    value = json.dumps(
        {"event": event.model_dump(), "error": error},
        ensure_ascii=False,
    )
    failures = []
    producer.produce(
        topic=settings.kafka_dlt_topic,
        key=event.event_id,
        value=value.encode("utf-8"),
        on_delivery=lambda err, _msg: failures.append(err) if err else None,
    )
    if producer.flush(timeout=5) or failures:
        # Stop before the offset is committed, so the ticket is read again after a restart.
        raise RuntimeError(f"[{event.event_id[:8]}] Could not write to the dead-letter topic")
    logger.warning("[%s] Sent to dead-letter topic: %s", event.event_id[:8], error)


def main():
    consumer = Consumer(
        {
            "bootstrap.servers": settings.kafka_bootstrap_servers,
            "group.id": "triage-consumer",
            "auto.offset.reset": "earliest",
            "enable.auto.commit": False,
        }
    )
    consumer.subscribe([settings.kafka_topic])

    dlt_producer = Producer({"bootstrap.servers": settings.kafka_bootstrap_servers})
    retry_counts: dict[str, int] = {}

    start_http_server(settings.metrics_port)
    logger.info("Metrics server started on port %d", settings.metrics_port)
    logger.info("Consuming from topic '%s'", settings.kafka_topic)
    logger.info("Broker: %s | Model: %s", settings.kafka_bootstrap_servers, settings.gemini_model)
    logger.info("Max retries before DLT: %d", settings.max_retries)

    try:
        while True:
            msg = consumer.poll(timeout=1.0)
            if msg is None:
                continue

            if msg.error():
                if msg.error().code() == KafkaError._PARTITION_EOF:
                    continue
                logger.error("Consumer error: %s", msg.error())
                continue

            raw = json.loads(msg.value().decode("utf-8"))
            event = SupportTicketEvent.model_validate(raw)

            logger.info(
                "[%s] Processing: %s — %s",
                event.event_id[:8], event.customer_name, event.subject,
            )

            try:
                t0 = time.monotonic()
                result = triage_ticket(event)
                TRIAGE_DURATION.labels(step="total").observe(time.monotonic() - t0)
            except Exception as e:
                err_str = str(e)
                is_retryable = "429" in err_str or "503" in err_str
                error_type = "llm_retryable" if is_retryable else "llm_permanent"
                TRIAGE_ERRORS.labels(error_type=error_type).inc()
                TRIAGE_RETRIES.inc()
                retries = retry_counts.get(event.event_id, 0) + 1
                retry_counts[event.event_id] = retries

                if retries >= settings.max_retries:
                    _send_to_dlt(dlt_producer, event, str(e))
                    DLT_EVENTS.inc()
                    retry_counts.pop(event.event_id, None)
                    consumer.commit(message=msg)
                else:
                    logger.warning(
                        "[%s] LLM error (attempt %d/%d): %s",
                        event.event_id[:8], retries, settings.max_retries, e,
                    )
                    time.sleep(2**retries)
                    # poll() has already moved on, so go back to read this ticket again.
                    # Without this, the next ticket's commit would skip it for good.
                    consumer.seek(TopicPartition(msg.topic(), msg.partition(), msg.offset()))
                continue

            retry_counts.pop(event.event_id, None)

            EVENTS_PROCESSED.labels(
                category=result.category.value,
                urgency=result.urgency.value,
            ).inc()

            logger.info(
                "[%s] Result: %s | %s | %s",
                event.event_id[:8], result.category.value, result.urgency.value,
                result.suggested_action.value,
            )

            with DB_SAVE_DURATION.time():
                saved = save_triage_result(event, result)
            if saved:
                logger.info("[%s] Saved to database", event.event_id[:8])
            else:
                logger.info("[%s] Already processed (duplicate)", event.event_id[:8])

            consumer.commit(message=msg)
    except KeyboardInterrupt:
        logger.info("Shutting down consumer...")
    finally:
        consumer.close()


if __name__ == "__main__":
    main()

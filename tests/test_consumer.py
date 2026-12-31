"""Runs the real consumer loop against librdkafka's built-in in-memory broker."""

import json
from collections import Counter

import pytest
from confluent_kafka import Consumer, Producer, TopicPartition

from triage_pipeline import consumer
from triage_pipeline.config import settings
from triage_pipeline.models import SuggestedAction, TicketCategory, TriageResult, Urgency


@pytest.fixture
def broker(monkeypatch):
    producer = Producer({"test.mock.num.brokers": 1})
    [node] = producer.list_topics(timeout=10).brokers.values()
    monkeypatch.setattr(settings, "kafka_bootstrap_servers", f"{node.host}:{node.port}")
    monkeypatch.setattr(consumer, "start_http_server", lambda port: None)
    monkeypatch.setattr(consumer.time, "sleep", lambda seconds: None)
    return producer


def send(producer, *event_ids):
    for event_id in event_ids:
        ticket = {
            "event_id": event_id,
            "customer_name": "Test",
            "customer_email": "test@example.com",
            "subject": "s",
            "message": "m",
        }
        # One key puts every ticket on the same partition, so their order is fixed.
        producer.produce(settings.kafka_topic, key="same", value=json.dumps(ticket).encode())
    producer.flush(5)


def run_until_saved(monkeypatch, last_id, failures):
    """Run the consumer until last_id is saved. failures: how often each ticket fails first."""
    tries, saved = Counter(), []

    def triage(event):
        tries[event.event_id] += 1
        if tries[event.event_id] <= failures.get(event.event_id, 0):
            raise ValueError("bad model output")
        return TriageResult(
            event_id=event.event_id,
            category=TicketCategory.GENERAL_INQUIRY,
            urgency=Urgency.LOW,
            suggested_action=SuggestedAction.AUTO_RESPOND,
            reasoning="r",
        )

    def save(event, result):
        saved.append(event.event_id)
        if event.event_id == last_id:
            raise KeyboardInterrupt  # how the consumer is stopped by hand
        return True

    monkeypatch.setattr(consumer, "triage_ticket", triage)
    monkeypatch.setattr(consumer, "save_triage_result", save)
    consumer.main()
    return tries, saved


def dead_letters(count):
    reader = Consumer(
        {"bootstrap.servers": settings.kafka_bootstrap_servers, "group.id": "test-reader"}
    )
    reader.assign([TopicPartition(settings.kafka_dlt_topic, p, 0) for p in range(4)])
    messages = [m for _ in range(20) if (m := reader.poll(0.2)) and not m.error()]
    reader.close()
    assert len(messages) == count
    return [json.loads(m.value())["event"]["event_id"] for m in messages]


def test_ticket_that_fails_once_is_retried_before_the_next_one(broker, monkeypatch):
    send(broker, "flaky", "next")
    tries, saved = run_until_saved(monkeypatch, "next", {"flaky": 1})
    assert saved == ["flaky", "next"]
    assert tries["flaky"] == 2


def test_ticket_that_keeps_failing_goes_to_the_dead_letter_topic(broker, monkeypatch):
    send(broker, "bad", "next")
    tries, saved = run_until_saved(monkeypatch, "next", {"bad": 99})
    assert tries["bad"] == settings.max_retries
    assert saved == ["next"]
    assert dead_letters(1) == ["bad"]


def test_ticket_is_not_skipped_when_the_dead_letter_topic_is_unavailable(broker, monkeypatch):
    class BrokenProducer:
        def __init__(self, config):
            pass

        def produce(self, **kwargs):
            pass

        def flush(self, timeout):
            return 1  # one message still waiting to be sent

    monkeypatch.setattr(consumer, "Producer", BrokenProducer)
    send(broker, "bad", "next")
    with pytest.raises(RuntimeError, match="dead-letter"):
        run_until_saved(monkeypatch, "next", {"bad": 99})

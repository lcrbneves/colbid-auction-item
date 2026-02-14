from __future__ import annotations

import json
import threading
from dataclasses import dataclass
from typing import Optional

import pika

from app.config import settings


@dataclass
class MessagePublisher:
    url: str
    exchange: str = "amq.topic"

    _connection: Optional[pika.BlockingConnection] = None
    _channel: Optional[pika.adapters.blocking_connection.BlockingChannel] = None
    _lock: threading.Lock = threading.Lock()

    def _ensure_channel(self) -> pika.adapters.blocking_connection.BlockingChannel:
        with self._lock:
            if self._connection and self._channel and self._channel.is_open:
                return self._channel
            params = pika.URLParameters(self.url)
            self._connection = pika.BlockingConnection(params)
            ch = self._connection.channel()
            ch.exchange_declare(exchange=self.exchange, exchange_type="topic", durable=True)
            self._channel = ch
            return ch

    def publish(self, routing_key: str, message: dict | str) -> None:
        try:
            ch = self._ensure_channel()
            body = message if isinstance(message, str) else json.dumps(message)
            ch.basic_publish(
                exchange=self.exchange,
                routing_key=routing_key,
                body=body.encode("utf-8") if isinstance(body, str) else body,
                properties=pika.BasicProperties(content_type="application/json", delivery_mode=2),
            )
        except Exception:
            # Fail-safe: do not crash the request flow on broker issues
            # In a real system, log this using a proper logger/observability stack
            pass


_publisher_instance: Optional[MessagePublisher] = None
_publisher_lock = threading.Lock()


def get_publisher() -> MessagePublisher:
    global _publisher_instance
    if _publisher_instance is None:
        with _publisher_lock:
            if _publisher_instance is None:
                _publisher_instance = MessagePublisher(settings.rabbitmq_url)
    return _publisher_instance

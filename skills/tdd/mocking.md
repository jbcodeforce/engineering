# When to mock

Mock at **system boundaries** only: external APIs (payment, email), message brokers, time and randomness, the network, and sometimes the file system or a database (prefer a real test database or in-memory one).

Own classes, internal collaborators and anything you control run for real.

## Prefer a fake to a mock

A **fake** is a small working stand-in with the same interface. The test asserts on outcomes (what the fake holds afterwards), not on calls.

```python
class FakeProducer:
    """Stands in for confluent_kafka.Producer at the boundary."""
    def __init__(self):
        self.sent: list[tuple[str, bytes]] = []

    def produce(self, topic, value):
        self.sent.append((topic, value))

    def flush(self):
        pass


def test_order_is_published():
    producer = FakeProducer()
    place_order(order, producer=producer)
    assert producer.sent == [("orders", b'{"id": 1}')]
```

Java: a hand-written `FakeProducer implements OrderPublisher`, or Mockito `mock(...)` with stubbed returns and no `verify`.

## Design the boundary for substitution

Inject dependencies, return results, and keep the surface small: see "Designing for testability" in the `codebase-design` skill. Its dependency categories say which boundaries need a port and which a local stand-in.

Define each boundary as a small interface you own (a `Protocol` in Python, an interface in Java), with one method per external operation, not one generic fetcher with conditionals. Each fake then returns one shape, and a test shows which operations it uses.

```python
class Orders(Protocol):
    def get_user(self, user_id: str) -> User: ...
    def create_order(self, data: NewOrder) -> Order: ...
```

## Python tools by boundary

| Boundary | Use |
| --- | --- |
| Time | inject a `clock` callable, or `freezegun` / `time-machine` |
| Environment, config | `monkeypatch.setenv`, `monkeypatch.setattr` on the third-party object |
| HTTP | `httpx.MockTransport`, `responses` (requests) or `respx`, in place of patching your client |
| Files | `tmp_path` |
| Database | real SQLite in memory, or Testcontainers when the dialect matters |
| Kafka | a fake producer or consumer behind your interface; Testcontainers for contract tests |
| Anything else third-party | `unittest.mock.create_autospec(Client, instance=True)`, so the stub rejects calls the real API does not have |

Java counterparts: `Clock.fixed`, WireMock or MockWebServer for HTTP, Testcontainers for databases and Kafka, `@TempDir`.

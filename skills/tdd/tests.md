# Good and bad tests

Python (pytest) first, Java (JUnit 5) beside it. The rules are the same in both.

## Good: behaviour through the public interface

```python
def test_user_can_checkout_with_valid_cart():
    cart = Cart()
    cart.add(Product("book", price=1200))
    receipt = checkout(cart, payment_method=FakePayment())
    assert receipt.status == "confirmed"
```

```java
@Test
void userCanCheckoutWithValidCart() {
    var cart = new Cart();
    cart.add(new Product("book", 1200));
    var receipt = checkout(cart, new FakePayment());
    assertEquals("confirmed", receipt.status());
}
```

- Name states WHAT the system does, not HOW.
- Uses the public API only; survives internal refactors.
- One behaviour per test; arrange, act, assert in that order.

## Bad: coupled to the implementation

```python
# BAD: asserts on a collaborator call
def test_checkout_calls_payment_service(mocker):
    pay = mocker.patch("shop.payment.process")
    checkout(cart, payment_method)
    pay.assert_called_once_with(cart.total)
```

Red flags: patching your own modules, `assert_called*` or `call_count`, private members (`obj._items`, `setAccessible(true)`), a name that describes HOW, a test that breaks on a refactor that changed no behaviour. `tdd.py lint` finds all of these.

```python
# BAD: bypasses the interface to verify
def test_create_user_saves_row(db):
    create_user(name="Alice")
    assert db.execute("SELECT 1 FROM users WHERE name = 'Alice'").fetchone()

# GOOD: verifies through the interface
def test_created_user_is_retrievable():
    user = create_user(name="Alice")
    assert get_user(user.id).name == "Alice"
```

## Bad: tautological

The expected value restates the implementation, so the test always agrees with the code.

```python
# BAD
def test_calculate_total():
    items = [Item(price=10), Item(price=5)]
    assert calculate_total(items) == sum(i.price for i in items)

# GOOD: independent literal
def test_calculate_total_sums_line_items():
    assert calculate_total([Item(price=10), Item(price=5)]) == 15
```

## Many cases, one behaviour

Parametrize with literals instead of looping or copying the test:

```python
@pytest.mark.parametrize(
    ("items", "expected"),
    [([], 0), ([Item(10)], 10), ([Item(10), Item(5)], 15)],
    ids=["empty", "single", "two-items"],
)
def test_calculate_total(items, expected):
    assert calculate_total(items) == expected
```

Java: `@ParameterizedTest` with `@CsvSource` or `@MethodSource`.

## Setup and expected failures

- Fixtures build real objects (`tmp_path` for files, a real in-memory database); keep them small and local to the test module.
- Expected exceptions: `with pytest.raises(OutOfStock, match="book"):` (Java: `assertThrows`). Assert the type and the message that matters, not the stack.

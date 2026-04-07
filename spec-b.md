# Spec: Consider MRO when obtaining marks for classes

## Background

When a test class inherits from multiple base classes that each carry `pytestmark` markers,
only the markers from whichever base appears first in the MRO are collected. The others are
silently dropped because `getattr(obj, "pytestmark", [])` follows Python's normal attribute
lookup (MRO-first) and stops at the first hit.

Example that currently loses `bar`:
```python
@pytest.mark.foo
class Foo: pass

@pytest.mark.bar
class Bar: pass

class TestDings(Foo, Bar):   # MRO: TestDings → Foo → Bar → object
    def test_dings(self): pass   # only gets "foo", not "bar"
```

The fix is in `get_unpacked_marks`: for class objects, walk `__mro__` and read each
class's `__dict__` directly rather than using `getattr` which short-circuits at the first
hit.

---

## Files to modify

- `src/_pytest/mark/structures.py` — change `get_unpacked_marks` to accept a
  `consider_mro: bool = True` parameter; when `True` and `obj` is a `type`, collect
  marks from each class in `reversed(obj.__mro__)` via `cls.__dict__.get("pytestmark",
  [])` instead of `getattr`. Update `store_mark` to call
  `get_unpacked_marks(obj, consider_mro=False)` so that writing a mark to a class does
  not redundantly expand inherited marks into the stored list.

## Context files

- `src/_pytest/python.py:305-318` — `PyobjMixin.obj` property: calls
  `get_unpacked_marks(self.obj)` to populate `self.own_markers` for a Class node. This
  is the primary consumer that needs MRO-aware behaviour.
- `src/_pytest/python.py:1717` — `Function.__init__`: calls
  `get_unpacked_marks(self.obj)` for function objects; functions are not `type` instances
  so the MRO path won't be taken — no change in behaviour.
- `src/_pytest/nodes.py:363-382` — `Node.iter_markers`: walks the pytest node tree
  (Module → Class → Function), not the Python class MRO. Understand this so the fix is
  not placed here by mistake.
- `testing/test_mark.py:541-562` — existing `test_mark_decorator_baseclasses_merged`
  test for single-chain inheritance; must continue to pass unchanged.
- `testing/test_mark.py:694-704` — `assert_markers` helper used by existing tests;
  reuse it in new tests.

---

## Acceptance criteria

- [ ] A test class inheriting from two marked base classes (e.g. `Foo` with `@pytest.mark.foo`
  and `Bar` with `@pytest.mark.bar`) has **both** markers collected on its test methods.
- [ ] Existing single-chain inheritance behaviour is preserved: markers from
  `Base → Base2 → Test` still appear in base-to-leaf order.
- [ ] Markers are not duplicated when a class appears more than once in the traversal
  (diamond inheritance).
- [ ] `store_mark` does not write inherited marks into a class's own `pytestmark` list
  (i.e. `@pytest.mark.x` applied to `class Foo(Base)` does not copy `Base`'s marks into
  `Foo.__dict__["pytestmark"]`).
- [ ] `get_unpacked_marks(func)` for a plain function is unchanged.
- [ ] All pre-existing marker tests pass: `pytest testing/test_mark.py`.

---

## Build/test

```
# Run the full marker test suite
python -m pytest testing/test_mark.py -x -q

# Run only the tests most directly affected
python -m pytest testing/test_mark.py -x -q -k "baseclas or mro or multiple_inherit"
```

---

## Tests

Add a new test method to the existing `TestMarkDecorator` class in `testing/test_mark.py`,
adjacent to `test_mark_decorator_baseclasses_merged` (line 541).

### test_mark_decorator_baseclasses_multiple_inheritance

```python
def test_mark_decorator_baseclasses_multiple_inheritance(self, pytester):
    """Markers from all bases in multiple-inheritance are collected (MRO-aware)."""
    p = pytester.makepyfile("""
        import pytest

        @pytest.mark.foo
        class Foo:
            pass

        @pytest.mark.bar
        class Bar:
            pass

        class TestDings(Foo, Bar):
            def test_dings(self):
                pass
    """)
    items, _ = pytester.inline_genitems(p)
    self.assert_markers(items, test_dings=("foo", "bar"))
```

### test_mark_decorator_multiple_inheritance_own_mark

```python
def test_mark_decorator_multiple_inheritance_own_mark(self, pytester):
    """Own mark on the test class is preserved alongside inherited marks."""
    p = pytester.makepyfile("""
        import pytest

        @pytest.mark.foo
        class Foo:
            pass

        @pytest.mark.bar
        class Bar:
            pass

        @pytest.mark.baz
        class TestDings(Foo, Bar):
            def test_dings(self):
                pass
    """)
    items, _ = pytester.inline_genitems(p)
    self.assert_markers(items, test_dings=("foo", "bar", "baz"))
```

### test_mark_decorator_diamond_no_duplicate

```python
def test_mark_decorator_diamond_no_duplicate(self, pytester):
    """Diamond inheritance does not duplicate markers from the shared base."""
    p = pytester.makepyfile("""
        import pytest

        @pytest.mark.base
        class Base:
            pass

        class Left(Base):
            pass

        class Right(Base):
            pass

        class TestDiamond(Left, Right):
            def test_x(self):
                pass
    """)
    items, _ = pytester.inline_genitems(p)
    markers = [m.name for m in items[0].iter_markers()]
    assert markers.count("base") == 1, "base marker must appear exactly once"
```

**Postcondition helper** — use `assert_markers` (already in the file) for set-based
checks. For the duplicate check, use the list-count pattern shown above.

---

## Invariants

`BehaviorPreservation(get_unpacked_marks, single-chain inheritance)` — the MRO path when
there is no branching must yield the same result as the old `getattr` path.  
Verified by: `test_mark_decorator_baseclasses_merged` must continue to pass unchanged.

`StoreMark_NoBloat` — `store_mark(cls, mark)` must write only the class's own previously
stored marks plus the new mark into `cls.pytestmark`. It must **not** expand inherited marks
into the stored list. Verified by: after `store_mark`, `cls.__dict__["pytestmark"]` does
not contain marks that belong to a base class.

---

## Patterns

**ReadOwn vs ReadAll split** for `get_unpacked_marks`:
- Introduce `consider_mro: bool = True` parameter (default `True` for the public API).
- `store_mark` calls `get_unpacked_marks(obj, consider_mro=False)` — reads only own marks.
- All other callers use the default (`consider_mro=True`).
- No existing pattern in the repo; introduce it explicitly in `structures.py`.

---

## Enumerations

**Callers of `get_unpacked_marks`** — agent must handle all of them:
1. `src/_pytest/mark/structures.py:391` — inside `store_mark` → must pass `consider_mro=False`
2. `src/_pytest/python.py:314` — `PyobjMixin.obj` property (Class node) → keep default `True`
3. `src/_pytest/python.py:1717` — `Function.__init__` → keep default `True` (functions are
   not `type` so MRO branch is never entered anyway)

**`reversed(obj.__mro__)` traversal** — the agent must handle all entries:
- `object` itself: `__dict__` will not have `pytestmark`, so `get(..., [])` returns `[]` — safe.
- Abstract/mixin bases with no marker: same — returns `[]` — safe.
- Class with `pytestmark` as a single `MarkDecorator` (not a list): the existing
  `if not isinstance(..., list)` normalisation must also apply per-class inside the loop.

**Exit paths in `get_unpacked_marks` after change**:
1. `obj` is not a `type` (function, method): original `getattr` path — unchanged.
2. `obj` is a `type`, `consider_mro=False`: original `getattr` path — needed by `store_mark`.
3. `obj` is a `type`, `consider_mro=True`: new MRO-walk path.

---

## DO NOT change

- `src/_pytest/nodes.py` — `iter_markers` / `iter_markers_with_node` walk the pytest
  node tree, not the Python class hierarchy; do not alter this logic.
- `src/_pytest/mark/structures.py` — `normalize_mark_list` signature or semantics.
- `src/_pytest/python.py:430-471` — `PyCollector.collect()` MRO traversal for methods;
  unrelated to marker collection.
- The `assert_markers` helper in `testing/test_mark.py`; reuse it as-is.

---

## Configuration

No configuration values. The MRO-aware behaviour applies unconditionally for class objects.

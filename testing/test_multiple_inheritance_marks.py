"""Test for multiple inheritance with markers (issue #10356)."""
import pytest
from _pytest.mark.structures import get_unpacked_marks


class TestMultipleInheritanceMarks:
    """Test that marks from multiple base classes are collected correctly."""

    def test_multiple_inheritance_marks_on_class(self) -> None:
        """Test that markers from multiple base classes are collected."""
        @pytest.mark.foo
        class Foo:
            pass

        @pytest.mark.bar
        class Bar:
            pass

        class TestDings(Foo, Bar):
            """Test class inheriting from multiple base classes with markers."""
            pass

        # Get marks from TestDings
        marks = list(get_unpacked_marks(TestDings))
        mark_names = {mark.name for mark in marks}

        # Both foo and bar should be present
        assert "foo" in mark_names
        assert "bar" in mark_names
        assert len(marks) == 2

    def test_multiple_inheritance_marks_mro_precedence(self) -> None:
        """Test that MRO determines precedence when same marker appears in multiple bases."""
        @pytest.mark.shared_marker(value=1)
        class Foo:
            pass

        @pytest.mark.shared_marker(value=2)
        class Bar:
            pass

        class TestDings(Foo, Bar):
            """Test class inheriting from multiple base classes with same marker."""
            pass

        marks = list(get_unpacked_marks(TestDings))
        shared_marks = [m for m in marks if m.name == "shared_marker"]

        # Should have exactly one shared_marker (from Foo due to MRO)
        assert len(shared_marks) == 1
        assert shared_marks[0].args == (1,)

    def test_marks_on_derived_class_take_precedence(self) -> None:
        """Test that marks on the derived class take precedence over inherited marks."""
        @pytest.mark.foo
        class Foo:
            pass

        @pytest.mark.bar
        class Bar:
            pass

        @pytest.mark.baz
        class TestDings(Foo, Bar):
            """Test class with its own marker."""
            pass

        marks = list(get_unpacked_marks(TestDings))
        mark_names = {mark.name for mark in marks}

        # All three markers should be present
        assert "foo" in mark_names
        assert "bar" in mark_names
        assert "baz" in mark_names
        assert len(marks) == 3

    def test_deep_inheritance_chain(self) -> None:
        """Test marks collection in deep inheritance chains."""
        @pytest.mark.alpha
        class A:
            pass

        @pytest.mark.beta
        class B(A):
            pass

        @pytest.mark.gamma
        class C:
            pass

        class D(B, C):
            """Test class inheriting from B (which inherits from A) and C."""
            pass

        marks = list(get_unpacked_marks(D))
        mark_names = {mark.name for mark in marks}

        # Should have alpha (from A via B), beta (from B), and gamma (from C)
        assert "alpha" in mark_names
        assert "beta" in mark_names
        assert "gamma" in mark_names
        assert len(marks) == 3

    def test_no_duplicate_marks(self) -> None:
        """Test that marks are not duplicated even if they appear in multiple places."""
        @pytest.mark.shared
        class A:
            pass

        @pytest.mark.shared
        class B(A):
            pass

        class C(B):
            pass

        marks = list(get_unpacked_marks(C))
        shared_marks = [m for m in marks if m.name == "shared"]

        # Should have exactly one shared mark (from B, which is first in MRO)
        assert len(shared_marks) == 1


def test_marks_collected_in_test_function() -> None:
    """Integration test: verify marks are collected when function is in marked class."""

    @pytest.mark.foo
    class FooBase:
        pass

    @pytest.mark.bar
    class BarBase:
        pass

    class TestClass(FooBase, BarBase):
        def test_method(self):
            pass

    # This would be tested by pytest itself when collecting the test
    # We can verify marks are available on the class
    marks = list(get_unpacked_marks(TestClass))
    mark_names = {mark.name for mark in marks}
    assert "foo" in mark_names
    assert "bar" in mark_names

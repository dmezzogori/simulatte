from __future__ import annotations

from typing import Any, ClassVar

import pytest

from simulatte.entities import Entity, StateSchema
from simulatte.environment import Environment
from simulatte.layout.dependencies import DependencyClosure
from simulatte.layout.errors import LayoutError
from simulatte.layout.layers import FileLayer
from simulatte.layout.layout import Layout
from simulatte.layout.lifecycle import PreparationState
from simulatte.layout.network import resolve_network
from simulatte.layout.refs import Address, NodeRef
from simulatte.layout.stages import StageSpec, ordered_stages
from simulatte.layout.types import Footprint
from simulatte.server import Server
from tests.layout.support import recorded

NO_NODES = {"type": "explicit", "nodes": [], "arcs": []}
STANDING = {"position": [0, 0, 0], "rotation": 0, "footprint": {"width": 1, "depth": 1}}
"""Where an obstacle stands: a network is compiled with obstacles that say it."""


class StageHall(Entity, kind="area"):
    state_schema: ClassVar[StateSchema] = StateSchema({})


def hall(width=12):
    return {
        "schema_version": "1.0",
        "placements": {"hall": {"kind": "area", "footprint": {"width": width, "depth": 3}}},
    }


@pytest.fixture
def compiled(monkeypatch):
    """The values that each compilation of a network is given."""
    seen = []

    def compile_network(values, closure, *, limits):
        seen.append(values)
        return resolve_network(values, closure, limits=limits)

    monkeypatch.setattr("simulatte.layout.layout.resolve_network", compile_network)
    return seen


def selected(values, predicate):
    """The placements of `values` that `predicate` selects."""
    return DependencyClosure().select(values, ("placements",), predicate)


def with_hall(data=None):
    """The coordinator of a layout, with the layout file `data`, whose environment has a hall placed in code."""
    env = Environment()
    layout = env.layout if data is None else Layout.from_dict(env, data)
    area = StageHall()
    env.entities.attach(area, name="hall")
    layout.place(area, footprint=Footprint(12, 3))
    return layout._coordinator


@pytest.mark.parametrize("width,count", [(12, 4), (6, 2)])
def test_stages_use_file_width_and_preserve_orphans(width, count):
    file = hall(width)
    file["placements"].update({f"machine-{i:02}": {"kind": "server", "rotation": 5} for i in range(4)})
    engine = with_hall(file)
    env = engine.env
    width_ref = engine.layout.ref("placements", "hall", "footprint", "width")
    called = []

    @engine.stage("machines", reads=[width_ref])
    def machines(ctx):
        assert ctx.env is engine.env and ctx.layout is engine.layout
        for i in range(int(ctx.physical(width_ref) / 3)):
            name = f"machine-{i:02}"
            Server(env=ctx.env, capacity=1, name=name)
            engine.declare({"placements": {name: {"kind": "server", "position": [i * 3, 0, 0]}}})
        called.append("machines")

    result = engine.prepare()
    assert engine.prepare() is result
    assert engine.state is PreparationState.FINALIZED
    assert called == ["machines"]
    assert [entity.id for entity in env.entities.live()] == ["hall", *(f"machine-{i:02}" for i in range(count))]
    assert env.now == 0
    assert len(result.values.data["placements"]) == count + 1
    assert sum(d.code == "orphan-placement" for d in result.diagnostics) == 4 - count


@pytest.mark.parametrize("after", [((), (), ()), (("c",), (), ()), (("declare",), ("a",), ("a",))])
def test_stable_order(after):
    stages = [StageSpec(name, lambda ctx: None, (), deps) for name, deps in zip("abc", after)]
    expected = ["b", "c", "a"] if after[0] == ("c",) else list("abc")
    assert [s.name for s in ordered_stages(stages)] == expected


@pytest.mark.parametrize(
    "names,deps", [(["a", "a"], [(), ()]), (["a"], [("missing",)]), (["a", "b"], [("b",), ("a",)])]
)
def test_invalid_topology_before_callbacks(names, deps):
    with pytest.raises(LayoutError):
        ordered_stages([StageSpec(n, lambda ctx: pytest.fail("callback"), (), d) for n, d in zip(names, deps)])


def test_whole_target_freeze_includes_absence():
    engine = with_hall()
    rotation = engine.layout.ref("placements", "hall", "rotation")

    @engine.stage("read", reads=[rotation])
    def read(ctx):
        assert ctx.physical(rotation, default=0) == 0
        engine.declare({"placements": {"hall": {"kind": "area", "rotation": 0}}})

    with pytest.raises(LayoutError, match="frozen"):
        engine.prepare()
    assert engine.state is PreparationState.FAILED
    with pytest.raises(LayoutError, match="failed"):
        engine.prepare()


def test_barrier_once_and_bind_dependency(compiled):
    calls = []
    engine = Environment().layout._coordinator
    engine.declare({"network": NO_NODES})
    graph_ref = engine.layout.graph()

    @engine.stage("consumer", reads=[graph_ref])
    def consumer(ctx):
        assert len(compiled) == 1 and ctx.graph(graph_ref) is engine.network.graph
        calls.append("stage")
        Server(env=ctx.env, capacity=1, name="warehouse")
        engine.declare({"placements": {"warehouse": {"kind": "server", "visual": {"label": "new"}}}})

    label = engine.layout.ref("placements", "warehouse", "visual", "label")
    engine.on_bind("custom", lambda ctx: calls.append(ctx.physical(label)), reads=[label])
    engine.prepare()
    assert calls == ["stage", "new"] and len(compiled) == 1
    assert engine.physical(label) == "new"
    with pytest.raises(LayoutError, match="covered"):
        engine.physical(engine.layout.ref("placements", "warehouse", "position"), default=None)


@pytest.mark.parametrize("action", ["undeclared", "self", "future", "parent_self", "register", "reenter"])
def test_stage_access_and_lifecycle_failures_latch(action):
    engine = with_hall()
    width = engine.layout.ref("placements", "hall", "footprint", "width")
    own = engine.layout.ref("placements", "new", "rotation")
    saved = []
    reads = [own] if action == "future" else ([engine.layout.ref("placements")] if action == "parent_self" else [])

    @engine.stage("bad", reads=reads)
    def bad(ctx):
        saved.append(ctx)
        if action == "register":
            engine.stage("later", reads=[])(lambda ctx: None)
        elif action == "reenter":
            # Catching reentry does not turn a failed attempt into successful preparation.
            with pytest.raises(LayoutError, match="reentrant"):
                engine.prepare()
            with pytest.raises(LayoutError, match="no longer active"):
                ctx.physical(width)
        elif action in ("self", "parent_self"):
            Server(env=ctx.env, capacity=1, name="new")
            ctx.physical(own, default=0)
        else:
            ctx.physical(width)

    with pytest.raises(LayoutError):
        engine.prepare()
    assert engine.active_context is None and engine.state is PreparationState.FAILED
    for ctx in saved:
        with pytest.raises(LayoutError, match="no longer active"):
            ctx.physical(width)


@pytest.mark.parametrize(
    "field,patch",
    [
        ("grid", {"dx": 1, "dy": 1}),
        ("network", {"type": "explicit", "nodes": [], "arcs": []}),
    ],
)
@pytest.mark.parametrize("previous_read", [False, True])
def test_later_global_declaration_allowed_only_if_absent_unread(field, patch, previous_read):
    engine = Environment().layout._coordinator
    if previous_read:

        @engine.stage("read", reads=[engine.layout.ref(field)])
        def read(ctx):
            assert ctx.physical(engine.layout.ref(field), default=None) is None

    @engine.stage("add", reads=[])
    def add(ctx):
        engine.declare({field: patch})

    if previous_read:
        with pytest.raises(LayoutError, match="frozen"):
            engine.prepare()
    else:
        result = engine.prepare()
        assert result.values.data[field]
        assert any(q.descriptor["path"] == (field,) for q in engine.closure.queries)


@pytest.mark.parametrize("late", ["obstacle", "connector", "network", "grid", "overrides", "file_obstacle"])
def test_graph_producing_edits_after_barrier_rejected(late):
    file = {"schema_version": "1.0"}
    if late == "file_obstacle":
        file["placements"] = {"late": {"kind": "server", "obstacle": True}}
    engine = Layout.from_dict(Environment(), file)._coordinator
    engine.declare({"network": NO_NODES})

    @engine.stage("late", reads=[engine.layout.graph()])
    def add(ctx):
        if late in ("obstacle", "file_obstacle", "connector"):
            Server(env=ctx.env, capacity=1, name="late")
            patch = (
                {"kind": "server", "obstacle": True}
                if late == "obstacle"
                else {
                    "kind": "server",
                    "ports": {"p": {"position": [0, 0, 0], "approach": [1, 0, 0], "connector": {}}},
                }
            )
            engine.declare({"placements": {"late": patch}})
        else:
            engine.declare(
                {
                    late: {
                        "grid": {"dx": 1, "dy": 1},
                        "network": {"type": "explicit", "nodes": [], "arcs": []},
                        "overrides": [],
                    }[late]
                }
            )

    # A network declared before the barrier is frozen, so a second declaration of it is refused by that freeze.
    with pytest.raises(LayoutError, match="frozen" if late == "network" else "late-network-edit") as error:
        engine.prepare()
    assert error.value.diagnostics[0].code == "late-network-edit"


def test_network_selection_extends_negative_candidates_but_model_collection_does_not():
    engine = Environment().layout._coordinator
    engine.declare({"network": NO_NODES})

    @engine.stage("late", reads=[engine.layout.graph()])
    def late(ctx):
        Server(env=ctx.env, capacity=1, name="late")
        engine.declare({"placements": {"late": {"kind": "server", "visual": {"label": "ok"}}}})

    result = engine.prepare()
    assert recorded(engine.closure, result.values)
    patch = FileLayer({"schema_version": "1.0", "placements": {"late": {"kind": "server", "obstacle": True}}})
    assert ("placements",) in engine.closure.reevaluate(result.values.bundle.code_stages, patch)

    other = Environment().layout._coordinator

    @other.stage("read", reads=[other.layout.ref("placements")])
    def read(ctx):
        assert ctx.select(other.layout.ref("placements"), "obstacle") == ()

    @other.stage("add", reads=[])
    def add(ctx):
        other.attach_target("new", "warehouse")
        other.declare({"placements": {"new": {"kind": "warehouse"}}})

    with pytest.raises(LayoutError, match="frozen"):
        other.prepare()


def test_single_target_read_allows_unrelated_target_and_granted_parent_covers_children():
    engine = with_hall()
    parent = engine.layout.ref("placements", "hall", "footprint")

    @engine.stage("read", reads=[parent])
    def read(ctx):
        assert engine.physical(engine.layout.ref(*parent.path, "width")) == 12
        Server(env=ctx.env, capacity=1, name="new")

    engine.prepare()
    assert engine.physical(engine.layout.ref(*parent.path, "depth")) == 3


def test_unused_network_built_and_hooks_order_owner_node_binding(monkeypatch):
    calls = []
    published = []
    engine = Environment().layout._coordinator

    def watch(method, label, before=lambda: None):
        step = getattr(engine.layout, method)

        def watched(*args):
            calls.append(label)
            before()
            published.append(step(*args))
            return published[-1]

        monkeypatch.setattr(engine.layout, method, watched)

    def validating():
        assert engine.state is PreparationState.VALIDATING

    def finalizing():
        assert engine.closure.sealed

    watch("_build_network", "build")
    watch("_validate", "validate", validating)
    watch("_bind", "builtin-bind", lambda: engine.closure.bind("builtin", {"node": "n"}))
    watch("_finalize", "finalize", finalizing)
    ref = NodeRef(engine.layout, Address({"kind": "explicit", "id": "n"}))
    engine.declare({"network": {"type": "explicit", "nodes": [{"id": "n", "position": [0, 0, 0]}], "arcs": []}})

    def custom(ctx):
        assert ctx.layout is engine.layout
        assert ctx.node(ref) is engine.network.node(ref.address)
        assert ctx.graph(engine.layout.graph()) is engine.network.graph
        calls.append("custom")

    engine.on_bind("custom", custom, reads=[engine.layout.graph()])
    result = engine.prepare()
    assert result is published[-1] and engine.prepare() is result
    assert calls == ["build", "validate", "builtin-bind", "custom", "finalize"]
    assert engine.stage_records() == {
        "stages": [],
        "binders": [{"name": "custom", "reads": [{"kind": "graph"}], "after": []}],
    }
    assert "callback" not in engine.stage_records()["binders"][0]
    assert len(engine.closure.to_dict()["bindings"]) == 2


STEPS = ["_build_network", "_validate", "_bind", "_finalize"]
"""The methods of the layout that do the steps of a preparation."""


@pytest.mark.parametrize("hook", STEPS)
def test_hook_failure_and_context_cleanup(hook, monkeypatch):
    def fail(*args):
        raise RuntimeError("failed hook")

    engine = Environment().layout._coordinator
    monkeypatch.setattr(engine.layout, hook, fail)
    with pytest.raises(RuntimeError, match="failed hook"):
        engine.prepare()
    assert engine.state is PreparationState.FAILED and engine.active_context is None
    with pytest.raises(LayoutError, match="failed"):
        engine.prepare()


def test_declaration_and_finalization_guards_and_foreign_refs():
    engine = Environment().layout._coordinator
    with pytest.raises(LayoutError, match="unavailable"):
        engine.physical(engine.layout.ref("grid"))
    with pytest.raises(LayoutError, match="foreign"):
        engine.physical(Environment().layout.ref("grid"))
    engine.prepare()
    with pytest.raises(LayoutError, match="prohibited"):
        engine.attach_target("x", "server")
    with pytest.raises(LayoutError, match="prohibited"):
        engine.declare({})
    with pytest.raises(LayoutError, match="prohibited"):
        engine.on_bind("x", lambda ctx: None)


def test_prior_parent_read_survives_later_auto_fill_and_final_target_revalidation():
    engine = with_hall()

    @engine.stage("parent", reads=[engine.layout.ref("placements", "hall")])
    def parent(ctx):
        assert "rotation" not in ctx.physical(engine.layout.ref("placements", "hall"))

    engine.prepare()
    assert engine.values.data["placements"]["hall"]["rotation"] == 0  # filled by the automatic placement
    assert engine.physical(engine.layout.ref("placements", "hall", "rotation"), default=4) == 4
    assert not engine.closure.changed(engine.values)

    orphan = Environment().layout._coordinator
    orphan.declare(hall())
    orphan.stage("read", reads=[orphan.layout.ref("placements", "hall", "footprint")])(lambda ctx: None)
    with pytest.raises(LayoutError, match="frozen"):
        orphan.prepare()


def test_unused_bind_parent_read_rejects_auto_descendants():
    engine = with_hall()
    engine.on_bind(
        "parent",
        lambda ctx: pytest.fail("must validate grants first"),
        reads=[engine.layout.ref("placements", "hall")],
    )
    with pytest.raises(LayoutError, match="auto"):
        engine.prepare()


@pytest.mark.parametrize("hook", STEPS)
def test_reentry_cannot_be_swallowed_by_any_hook(hook, monkeypatch):
    calls = []
    engine = Environment().layout._coordinator

    def attempt(*args):
        with pytest.raises(LayoutError, match="reentrant"):
            engine.prepare()
        calls.append("swallowed")

    monkeypatch.setattr(engine.layout, hook, attempt)
    with pytest.raises(LayoutError, match="failed"):
        engine.prepare()
    assert engine.state is PreparationState.FAILED and calls == ["swallowed"]


@pytest.mark.parametrize("read_kind", ["foreign", "graph_undeclared", "node_undeclared", "no_network"])
def test_binding_reference_validation(read_kind):
    engine = Environment().layout._coordinator
    ref = NodeRef(engine.layout, Address({"kind": "explicit", "id": "a"}))
    reads = [engine.layout.graph()] if read_kind == "no_network" else []

    def bind(ctx):
        if read_kind == "foreign":
            ctx.graph(Environment().layout.graph())
        elif read_kind in ("graph_undeclared", "no_network"):
            ctx.graph(engine.layout.graph())
        else:
            ctx.node(ref)

    engine.on_bind("bad", bind, reads=reads)
    with pytest.raises(LayoutError):
        engine.prepare()
    assert engine.state is PreparationState.FAILED


def test_registration_validation_is_early_and_duplicate_attachment_rejected():
    engine = Environment().layout._coordinator
    with pytest.raises(LayoutError, match="stage name"):
        engine.stage("declare", reads=[])(lambda ctx: None)
    engine.stage("one", reads=[])(lambda ctx: None)
    with pytest.raises(LayoutError, match="duplicate stage"):
        engine.stage("one", reads=[])(lambda ctx: None)
    engine.on_bind("one", lambda ctx: None)
    with pytest.raises(LayoutError, match="duplicate binder"):
        engine.on_bind("one", lambda ctx: None)
    engine.attach_target("one", "server")
    with pytest.raises(LayoutError, match="already attached"):
        engine.attach_target("one", "server")
    other = Environment().layout._coordinator
    other.stage("one", reads=[engine.layout.ref("grid")])(
        lambda ctx: pytest.fail("foreign grant must fail before callback")
    )
    with pytest.raises(LayoutError, match="foreign"):
        other.prepare()


def test_target_provider_is_authoritative_and_unused_grants_are_physical():
    engine = Environment().layout._coordinator
    engine.attach_target("hall", "area")
    engine.declare(hall())
    engine.stage("one", reads=[engine.layout.ref("placements", "hall", "footprint", "width")])(lambda ctx: None)
    with pytest.raises(LayoutError, match="frozen"):
        engine.prepare()


def test_whole_placement_collection_prevents_unplaced_target_additions():
    engine = Environment().layout._coordinator

    @engine.stage("read", reads=[engine.layout.ref("placements")])
    def read(ctx):
        ctx.physical(engine.layout.ref("placements"), default={})

    @engine.stage("add", reads=[])
    def add(ctx):
        Server(env=ctx.env, capacity=1, name="new")

    with pytest.raises(LayoutError, match="frozen"):
        engine.prepare()


def test_stage_grants_reject_other_reference_types():
    with pytest.raises(LayoutError, match="ValueRef or GraphRef"):
        invalid_reads: Any = (NodeRef(object(), Address({"kind": "explicit", "id": "a"})),)
        StageSpec("bad", lambda ctx: None, invalid_reads)


def test_binding_cannot_consume_an_unmatched_code_target_even_with_default():
    engine = Environment().layout._coordinator
    engine.declare(hall())
    ref = engine.layout.ref("placements", "hall", "rotation")
    engine.on_bind("orphan", lambda ctx: ctx.physical(ref, default=0), reads=[ref])
    with pytest.raises(LayoutError, match="prior-stage target"):
        engine.prepare()


def test_network_barrier_excludes_unattached_code_obstacle_and_warns(compiled):
    engine = Environment().layout._coordinator
    engine.declare({"placements": {"ghost": {"kind": "server", "obstacle": True}}})
    result = engine.prepare()
    assert selected(compiled[0], "obstacle") == ()
    assert dict(compiled[0].targets) == {}
    assert dict(compiled[0].data["placements"]) == {}
    assert [(d.code, d.target) for d in result.diagnostics] == [("orphan-placement", "ghost")]
    assert all("ghost" not in query.targets for query in engine.closure.queries)
    assert not engine.closure.reevaluate(result.values.bundle.code_stages, engine.file_layer)


def test_filtered_network_view_preserves_pending_presentation_target_and_replay(compiled):
    data = {"schema_version": "1.0", "placements": {"late": {"kind": "server", "visual": {"label": "file label"}}}}
    file = FileLayer(data)
    engine = Layout.from_dict(Environment(), data)._coordinator
    engine.declare({"network": NO_NODES})
    engine.declare(
        {
            "placements": {
                "ghost": {"kind": "server", "obstacle": True},
                "late": {"kind": "server", "visual": {"label": "code label"}},
            }
        }
    )

    @engine.stage("earlier", reads=[])
    def earlier(ctx):
        Server(env=ctx.env, capacity=1, name="real")
        engine.declare({"placements": {"real": {"kind": "server", "obstacle": True, **STANDING}}})

    label = engine.layout.ref("placements", "late", "visual", "label")

    @engine.stage("later", reads=[engine.layout.graph(), label], after=["earlier"])
    def later(ctx):
        # Its code declaration is a prior-stage output, but did not make it a compiler candidate.
        assert ctx.physical(label) == "file label"
        Server(env=ctx.env, capacity=1, name="late")
        Server(env=ctx.env, capacity=1, name="new")
        engine.declare({"placements": {"new": {"kind": "server", "visual": {"label": "new"}}}})

    result = engine.prepare()
    assert len(compiled) == 1
    assert set(compiled[0].targets) == {"real"}
    assert selected(compiled[0], "obstacle") == ("real",)
    assert selected(compiled[0], "connector") == ()
    assert set(result.values.data["placements"]) == {"real", "late", "new"}
    assert [(d.code, d.target) for d in result.diagnostics] == [("orphan-placement", "ghost")]
    assert recorded(engine.closure, result.values)
    assert not engine.closure.reevaluate(result.values.bundle.code_stages, file)
    network_queries = [query for query in engine.closure.queries if query.origin == "network"]
    assert all(
        set(query.targets) == {"real", "late", "new"}
        for query in network_queries
        if query.descriptor["kind"] == "selection"
    )
    patch = FileLayer(
        {
            "schema_version": "1.0",
            "placements": {"late": {"kind": "server", "visual": {"label": "file label"}, "obstacle": True}},
        }
    )
    assert ("placements",) in engine.closure.reevaluate(result.values.bundle.code_stages, patch)


def test_pending_obstacle_attached_after_authoritative_barrier_is_late_edit(compiled):
    engine = Environment().layout._coordinator
    engine.declare({"network": NO_NODES})
    engine.declare({"placements": {"pending": {"kind": "server", "obstacle": True}}})

    @engine.stage("attach", reads=[engine.layout.graph()])
    def attach(ctx):
        Server(env=ctx.env, capacity=1, name="pending")

    with pytest.raises(LayoutError, match="late-network-edit"):
        engine.prepare()
    assert [selected(values, "obstacle") for values in compiled] == [()]


def test_network_barrier_includes_authoritatively_recognized_definitions(compiled):
    engine = Environment().layout._coordinator
    engine.declare(
        {
            "network": {"type": "explicit", "nodes": [{"id": "recognized", "position": [0, 0, 0]}], "arcs": []},
            "placements": {
                "recognized": {"kind": "node", "obstacle": True, **STANDING, "position": [5, 0, 0]},
                "ghost": {"kind": "server", "obstacle": True},
            },
        }
    )
    result = engine.prepare()
    assert [dict(values.targets) for values in compiled] == [{"recognized": "node"}]
    assert selected(compiled[0], "obstacle") == ("recognized",)
    assert set(result.values.data["placements"]) == {"recognized"}

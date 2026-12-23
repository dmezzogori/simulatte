from __future__ import annotations

import pytest

from simulatte.intralogistics.agv import AGVType
from simulatte.intralogistics.graph import Node
from simulatte.intralogistics.speed import TrapezoidalProfile


@pytest.fixture
def simple_speed_profile() -> TrapezoidalProfile:
    return TrapezoidalProfile(max_speed=2.0, acceleration=1.0, deceleration=1.0)


@pytest.fixture
def agv_type(simple_speed_profile: TrapezoidalProfile) -> AGVType:
    return AGVType(name="test-agv", speed_profile=simple_speed_profile, battery_capacity=100.0)


@pytest.fixture
def node_a() -> Node:
    return Node(id="A", x=0.0, y=0.0)


@pytest.fixture
def node_b() -> Node:
    return Node(id="B", x=10.0, y=0.0)

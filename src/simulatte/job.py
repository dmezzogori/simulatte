"""Job management and scheduling logic for jobshop simulations."""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from enum import Enum, auto
from typing import TYPE_CHECKING, Any, ClassVar

from simulatte._wire import wire_float
from simulatte.entities import Entity, FieldSpec, StateSchema
from simulatte.environment import Environment

if TYPE_CHECKING:  # pragma: no cover
    from collections.abc import Callable, Iterable, Sequence

    from simpy.core import SimTime

    from simulatte.server import Server


class JobType(Enum):
    """Enumeration of job types in the simulation."""

    PRODUCTION = auto()


class BaseJob(ABC):
    """Abstract base class for jobs flowing through the simulation.

    This class defines the common interface and state tracking for all job types.
    Concrete implementations (e.g. ProductionJob) extend this
    with type-specific attributes and behavior, and set ``id`` when they attach
    to the environment's entity registry.
    """

    __slots__ = (
        "_env",
        "_location",
        "_processing_times",
        "_servers",
        "created_at",
        "current_server",
        "done",
        "due_date",
        "finished_at",
        "id",
        "job_type",
        "priority_policy",
        "psp_exit_at",
        "release_evaluations",
        "rework",
        "routing",
        "servers_entry_at",
        "servers_exit_at",
        "sku",
    )

    id: str

    def __init__(
        self,
        *,
        env: Environment,
        job_type: JobType,
        sku: str,
        servers: Sequence[Server],
        processing_times: Sequence[float],
        due_date: SimTime,
        priority_policy: Callable[[Any, Server], float] | None = None,
    ) -> None:
        """Initialize a base job.

        Args:
            env: The simulation environment.
            job_type: Type of job (e.g. PRODUCTION).
            sku: Stock keeping unit identifier for the job.
            servers: Sequence of servers defining the job's routing.
            processing_times: Processing time at each server (must match servers length).
            due_date: Target completion time for the job.
            priority_policy: Optional function(job, server) -> float for priority calculation.
        """
        self._env = env
        self.id = None  # ty: ignore[invalid-assignment]  # set by attach; initialized so attach reads no unset slot
        self.job_type = job_type
        self.sku = sku
        self._servers = servers
        self._processing_times = processing_times
        self.due_date = due_date
        self.priority_policy = priority_policy

        self.routing: dict[Server, float] = dict(zip(self._servers, self._processing_times, strict=True))
        self.current_server: Server | None = None
        # Where the job is (spec §5.2): null, "psp:<id>", "queue:<server>", "server:<server>", "transit" or "done".
        self._location: str | None = None

        self.rework = False
        self.done = False
        self.release_evaluations = 0

        self.created_at: float = env.now
        self.psp_exit_at: SimTime | None = None
        self.servers_entry_at: dict[Server, SimTime | None] = dict.fromkeys(self._servers)
        self.servers_exit_at: dict[Server, SimTime | None] = dict.fromkeys(self._servers)
        self.finished_at: SimTime | None = None

    @abstractmethod
    def __repr__(self) -> str:
        """Return a string representation of the job."""

    @property
    def makespan(self) -> float:
        """Elapsed time since job creation, or total duration if finished."""
        if self.finished_at is not None:
            return self.finished_at - self.created_at
        return self._env.now - self.created_at

    @property
    def processing_times(self) -> tuple[float, ...]:
        """Immutable tuple of processing times for each server in the routing."""
        return tuple(self._processing_times)

    @property
    def servers(self) -> tuple[Server, ...]:
        """Immutable tuple of servers in the job's routing."""
        return tuple(self._servers)

    @property
    def server_processing_times(self) -> Iterable[tuple[Server, float]]:
        """Iterate over (server, processing_time) pairs in routing order."""
        yield from zip(self._servers, self._processing_times, strict=False)

    @property
    def server_queue_times(self) -> dict[Server, float | None]:
        """Queue time at each server (None if not yet entered)."""
        return {server: self.queue_time_at(server) for server in self._servers}

    def queue_time_at(self, server: Server) -> float | None:
        """Get the queue time at a specific server.

        Args:
            server: The server to get queue time for.

        Returns:
            Queue time, or None if not yet entered.
            If currently at server, returns time elapsed since entry.
        """
        entry_at = self.servers_entry_at[server]
        exit_at = self.servers_exit_at[server]
        if entry_at is not None and exit_at is not None:
            return exit_at - entry_at - self.routing[server]
        if entry_at is not None:
            return self._env.now - entry_at
        return None

    @property
    def total_queue_time(self) -> float:
        """Sum of queue times across all servers (only for completed jobs).

        Raises:
            ValueError: If job is not done or has missing timing information.
        """
        if not self.done:
            raise ValueError("Job is not done. Cannot calculate total queue time.")

        queue_times = self.server_queue_times
        if None in queue_times.values():
            raise ValueError("Job has missing timing information. Cannot calculate total queue time.")

        return math.fsum(qt for qt in queue_times.values() if qt is not None)

    @property
    def slack_time(self) -> float:
        """Time remaining until the due date."""
        return self.due_date - self._env.now

    @property
    def time_in_system(self) -> float:
        """Total time from first server entry to last server exit.

        Raises:
            ValueError: If job is not done or missing timestamps.
        """
        last_server = self._servers[-1]
        first_server = self._servers[0]

        if (
            self.done
            and (end := self.servers_exit_at.get(last_server)) is not None
            and (start := self.servers_entry_at.get(first_server)) is not None
        ):
            return end - start

        raise ValueError("Job is not done or missing timestamps.")

    @property
    def time_in_shopfloor(self) -> float:
        """Alias for time_in_system."""
        return self.time_in_system

    @property
    def late(self) -> bool:
        """Whether the job is late (finished after due date, or current time past due)."""
        if self.done:
            return self.finished_at is not None and self.finished_at > self.due_date
        return self._env.now > self.due_date

    @property
    def is_in_psp(self) -> bool:
        """Whether the job is still waiting in the Pre-Shop Pool."""
        return self.psp_exit_at is None

    @property
    def time_in_psp(self) -> float:
        """Time spent waiting in the Pre-Shop Pool before release.

        Raises:
            ValueError: If job has not been released from PSP yet.
        """
        if self.psp_exit_at is None:
            raise ValueError("Job has not been released from PSP. Cannot calculate time in PSP.")
        return self.psp_exit_at - self.created_at

    @property
    def remaining_routing(self) -> tuple[Server, ...]:
        """Tuple of servers not yet visited by this job.

        NOTE: not yet entered means not entered in the queue.
        """
        return tuple(srv for srv in self._servers if self.servers_entry_at[srv] is None)

    @property
    def unfinished_routing(self) -> tuple[Server, ...]:
        """Tuple of servers whose operation is not yet completed.

        Includes the operation currently in progress (entered but not exited),
        unlike the entry-based `remaining_routing`. This is the set of
        operations whose work still has to be done.
        """
        return tuple(srv for srv in self._servers if self.servers_exit_at[srv] is None)

    @property
    def next_server(self) -> Server | None:
        """Next server to visit, or None if routing is complete."""
        if not self.is_in_psp:
            return next((srv for srv in self.servers_entry_at if self.servers_entry_at[srv] is None), None)
        return self.servers[0]

    @property
    def previous_server(self) -> Server | None:
        """Most recently exited server, or None if no servers visited yet."""
        for server in reversed(self.servers_exit_at.keys()):
            if self.servers_exit_at[server] is not None:
                return server
        return None

    @property
    def lateness(self) -> float:
        """Finish time minus due date (negative means early, positive means late).

        Raises:
            ValueError: If job is not done or missing finish time.
        """
        if self.done and self.finished_at is not None:
            return self.finished_at - self.due_date
        raise ValueError("Job is not done or missing finish time. Cannot calculate lateness.")

    @property
    def virtual_lateness(self) -> float:
        """Projected lateness if the job finished at current simulation time."""
        return self._env.now - self.due_date

    @property
    def virtual_tardy(self) -> bool:
        """True if job would be late if finished at current simulation time."""
        return self.virtual_lateness > 0

    @property
    def virtual_early(self) -> bool:
        """True if job would be early if finished at current simulation time."""
        return self.virtual_lateness < 0

    @property
    def virtual_in_window(self) -> bool:
        """True if current time is within ±7 time units of due date."""
        return self.would_be_finished_in_due_date_window(allowance=7)

    def is_finished_in_due_date_window(self, window_size: float = 7) -> bool:
        """Check if the completed job finished within the due date window.

        Args:
            window_size: Allowable deviation from due date (±window_size).

        Returns:
            True if finish time is within [due_date - window_size, due_date + window_size].

        Raises:
            ValueError: If job is not done or missing finish time.
        """
        if self.done and self.finished_at is not None:
            return self.due_date - window_size <= self.finished_at <= self.due_date + window_size
        raise ValueError("Job is not done or missing finish time. Cannot determine if finished in due date window.")

    def planned_release_date(self, allowance: float = 2.0) -> SimTime:
        """Calculate the planned release date from the Pre-Shop Pool.

        Args:
            allowance: Buffer time per server (accounts for queue waiting).

        Returns:
            Target release time: due_date - total_processing - (servers * allowance).
        """
        return self.due_date - (math.fsum(self._processing_times) + len(self._servers) * allowance)

    def starts_at(self, server: Server) -> bool:
        """Check if this job's routing begins at the given server.

        Args:
            server: The server to check.

        Returns:
            True if server is the first in this job's routing.
        """
        return self._servers[0] is server

    def planned_slack_time_at(self, server: Server, allowance: float = 0) -> float | None:
        """Compute backward slack time at a specific server in the routing.

        Calculates how much slack remains when arriving at *server*, working
        backward from the due date through downstream operations.

        Args:
            server: The server to compute slack time for.
            allowance: Additional buffer time per server.

        Returns:
            Slack time at the server, or None if the server is not in the
            routing or has already been exited.
        """
        if server not in self.servers_exit_at or self.servers_exit_at[server] is not None:
            return None
        pst = self.slack_time
        for srv, processing_time in reversed(list(self.server_processing_times)):
            pst -= processing_time + allowance
            if srv is server:
                return pst
        return None  # pragma: no cover

    def priority(self, server: Server) -> float:
        """Get priority value for this job at the given server.

        Args:
            server: The server to compute priority for.

        Returns:
            Priority value from policy function, or 0 if no policy is set.
        """
        if self.priority_policy is not None:
            return self.priority_policy(self, server)
        return 0

    def would_be_finished_in_due_date_window(self, allowance: float = 7) -> bool:
        """Check if current simulation time falls within the due date window.

        Args:
            allowance: Allowable deviation from due date (±allowance).

        Returns:
            True if current time is within [due_date - allowance, due_date + allowance].
        """
        return self.due_date - allowance <= self._env.now <= self.due_date + allowance


class ProductionJob(BaseJob, Entity, kind="job"):
    """A production job that flows through servers with optional material requirements.

    Production jobs represent manufacturing orders that require processing at one or more
    servers. They can optionally specify material requirements that must be delivered
    before processing can begin at each operation. Each job is an entity with id
    ``job-<n>`` (a per-environment counter).
    """

    __slots__ = ("__weakref__", "_op_index", "_shopfloor_id", "label", "material_requirements")

    state_schema: ClassVar[StateSchema] = StateSchema(
        {
            "sku": FieldSpec("str"),
            "routing": FieldSpec("str", collection="list"),
            "processing_times": FieldSpec("float", collection="list"),
            "op_index": FieldSpec("int", nullable=True),
            "location": FieldSpec("str", nullable=True),
            "due_date": FieldSpec("float"),
            "created_at": FieldSpec("float"),
            "finished_at": FieldSpec("float", nullable=True),
            "shopfloor": FieldSpec("str", nullable=True),
        }
    )

    def __init__(
        self,
        *,
        env: Environment,
        sku: str,
        servers: Sequence[Server],
        processing_times: Sequence[float],
        due_date: SimTime,
        priority_policy: Callable[[Any, Server], float] | None = None,
        material_requirements: dict[int, dict[str, int]] | None = None,
    ) -> None:
        """Initialize a production job.

        Args:
            env: The simulation environment.
            sku: Job SKU identifier.
            servers: Sequence of servers in the job's routing.
            processing_times: Processing time at each server.
            due_date: Target completion time.
            priority_policy: Optional function to compute priority at each server.
            material_requirements: Optional mapping from operation index to required
                materials. Format: {op_index: {product_name: quantity}}.
                Example: {0: {"steel": 2, "bolts": 10}} means operation 0 requires
                2 units of steel and 10 bolts to be delivered before processing.
        """
        super().__init__(
            env=env,
            job_type=JobType.PRODUCTION,
            sku=sku,
            servers=servers,
            processing_times=processing_times,
            due_date=due_date,
            priority_policy=priority_policy,
        )
        self.material_requirements = material_requirements or {}
        # Entity state with no other home; it stays null until shop-floor flow events set it.
        self._op_index: int | None = None
        self._shopfloor_id: str | None = None
        env.entities.attach(self)

    def __repr__(self) -> str:
        return f"ProductionJob(id='{self.id}', sku='{self.sku}')"

    def snapshot(self) -> dict[str, Any]:
        """Current entity state; times are floats and servers are referenced by id.

        Returns:
            The state, a mapping from field name to value, as events and traces record it.
        """
        finished_at = self.finished_at
        return {
            "sku": self.sku,
            "routing": [server.id for server in self._servers],
            "processing_times": [wire_float(pt) for pt in self._processing_times],
            "op_index": self._op_index,
            "location": self._location,
            "due_date": wire_float(self.due_date),
            "created_at": wire_float(self.created_at),
            "finished_at": None if finished_at is None else wire_float(finished_at),
            "shopfloor": self._shopfloor_id,
            "label": self.label,
        }

    def get_materials_for_operation(self, op_index: int) -> dict[str, int]:
        """Get material requirements for a specific operation.

        Args:
            op_index: The operation index (0-based).

        Returns:
            Dictionary mapping product names to required quantities,
            or empty dict if no materials required.
        """
        return self.material_requirements.get(op_index, {})

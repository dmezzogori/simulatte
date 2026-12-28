"""Loopback Studio startup, with model inspection confined to execution children."""

from __future__ import annotations

import socket

import uvicorn

from simulatte.execution.command import _named_values, _project, _stopping
from simulatte.execution.coordinator import Coordinator, selected_model
from simulatte.execution.slots import SlotConfig
from simulatte.execution.workers import load_workers
from simulatte.model import ParameterSchema, parse_parameters
from simulatte.studio.app import StudioServer
from simulatte.studio.server import announce, assets, server_config


def configure(args):
    def initial(prepared):
        model = selected_model(prepared.metadata)
        raw = _named_values(args.param)
        schema = ParameterSchema.from_dict(model["parameters"])
        # Parse only provided fields; absent required values remain form issues.
        names = {name for name, _ in raw}
        partial = ParameterSchema(tuple(field for field in schema.fields if field.name in names))
        return {
            "parameters": parse_parameters(partial, raw),
            "seed": args.seed,
            "stopping": _stopping(args, model["stopping"]),
            "level": args.level,
            "kpis": args.kpi,
        }

    return initial


def serve_studio(args):
    static = assets()
    spec, reference = _project(args)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", args.port))
        sock.listen(128)
        # Default local experiment slots plus the configured workers; a malformed workers.toml
        # is reported in state.get rather than stopping Studio. Remote slots connect only when used.
        try:
            workers, workers_error = tuple(load_workers().values()), None
        except ValueError as error:
            workers, workers_error = (), str(error)[:4096]
        with Coordinator(spec, reference=reference, slots=SlotConfig(workers=workers)) as coordinator:
            studio = StudioServer(
                coordinator,
                sock.getsockname()[1],
                static,
                timeout=args.timeout,
                configure=configure(args),
                workers_error=workers_error,
            )
            announce(studio, "Simulatte Studio", no_browser=args.no_browser)
            uvicorn.Server(server_config(studio.app)).run(sockets=[sock])

"""Run the trusted actor on a socket pair; execution remains in real children."""

from __future__ import annotations

import socket
import threading
from dataclasses import asdict

from simulatte._wire import unpack
from simulatte.execution.receipts import FragmentReceipt
from simulatte.execution.references import write_document
from simulatte.execution.schema import AttemptKey, InspectionRequest, _plain, inspection_id
from simulatte.execution.supervisor import Supervisor
from simulatte.execution.transport import FramedChannel


def inspection(documents, model="plant.py", runtime=None, attempt="b" * 32):
    """The key of an inspection of ``model`` and the reference to its request, which is written to ``documents``."""
    request = InspectionRequest(model=model, source_hash="a" * 64, runtime=runtime or {})
    return AttemptKey(inspection_id(request), attempt, 1), write_document(documents, "request", request.to_dict())


def terminal(channel, key):
    """The message that ends the attempt, and the bytes of the metadata before it, acknowledged as they came."""
    data = b""
    while (message := channel.receive(5)).type not in ("model_info", "result", "error", "cancelled"):
        assert message.type in ("artifact_fragment", "heartbeat", "diagnostics"), message.type
        if message.type == "artifact_fragment":
            segment, offset = _plain(message.body["segment"]), message.body["fragment_offset"]
            complete = offset + len(message.payload) == segment["length"]
            receipt = FragmentReceipt(segment["id"], offset, len(message.payload), segment["sha256"], complete)
            channel.send("ack", asdict(receipt), key=key)
            data += message.payload
    return message, data


def inspected(worker, key):
    """The metadata that an inspection of ``worker`` sends, and its last message."""
    message, data = terminal(worker, key)
    assert message.type == "model_info", message.body
    return _plain(unpack(data)), message


class WorkerHarness:
    def __init__(self, **supervisor):
        self.left, self.right = socket.socketpair()
        self.local = self.left.makefile("rwb", buffering=0)
        self.remote = self.right.makefile("rwb", buffering=0)
        self.channel = FramedChannel(self.local, self.local)
        self.worker_channel = FramedChannel(self.remote, self.remote)
        self.worker = Supervisor(self.worker_channel, **supervisor)
        self.thread = threading.Thread(target=self.worker.run_stdio)
        self.thread.start()
        self.channel.send("hello", {})

    def send(self, *args, **kwargs):
        self.channel.send(*args, **kwargs)

    def receive(self, timeout=5):
        return self.channel.receive(timeout)

    def close(self):
        self.channel.send("shutdown", {})
        self.channel.drain(1)
        self.thread.join(5)
        assert not self.thread.is_alive()
        self.left.shutdown(socket.SHUT_RDWR)
        self.channel.close()
        self.local.close()
        self.remote.close()
        self.left.close()
        self.right.close()

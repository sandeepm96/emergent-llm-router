import random
import threading
from collections.abc import Callable
from typing import Any, Optional, Tuple


class LLMRequestRouter:
    """Routes requests between Claude and GPT based on failure streaks."""

    CLAUDE = "claude"
    GPT = "gpt"

    def __init__(
        self,
        x_consecutive_claude_failures: int,
        y_consecutive_gpt_failures: int,
        performer: Optional[Callable[[Any, str], bool]] = None,
    ) -> None:
        self._x = x_consecutive_claude_failures
        self._y = y_consecutive_gpt_failures

        self._claude_failed_counter = 0
        self._gpt_failed_counter = 0
        self._lock = threading.Lock()

        # Injectable performer for tests/custom integrations.
        self._performer = performer or self._default_request_performer

    def route_request(self) -> Optional[str]:
        """
        Decide the processor to use.

        Rules:
        - Normal mode: route to Claude.
        - Claude down (>= X failures): 95% GPT, 5% Claude.
        - Claude down and GPT down (>= Y failures):
          90% error, 5% GPT, 5% Claude.
        """
        processor, _ = self._route_request_with_mode()
        return processor

    def _route_request_with_mode(self) -> Tuple[Optional[str], str]:
        """
        Internal routing helper returning selected processor and routing mode.

        Modes:
        - normal
        - claude_down_only
        - both_down
        """
        with self._lock:
            claude_down = self._claude_failed_counter >= self._x
            gpt_down = self._gpt_failed_counter >= self._y

        if not claude_down:
            return self.CLAUDE, "normal"

        roll = random.random()
        if not gpt_down:
            # Claude down only: 5% Claude, 95% GPT.
            if roll < 0.05:
                return self.CLAUDE, "claude_down_only"
            return self.GPT, "claude_down_only"

        # Both down: 90% error, 5% GPT, 5% Claude.
        if roll < 0.05:
            return self.CLAUDE, "both_down"
        if roll < 0.10:
            return self.GPT, "both_down"
        return None, "both_down"

    def perform_request(self, request: Any, processor: str) -> bool:
        """Execute request using selected processor and update counters."""
        success = self._performer(request, processor)
        self.update_request_failed_counters(success, processor)
        return success

    def process_request(self, request: Any) -> bool:
        """
        Route then perform a request.

        Returns False when routing decides to return an error.
        """
        processor, success, _ = self.process_request_with_result(request, log=True)
        if processor is None:
            return False
        return bool(success)

    def process_request_with_result(
        self, request: Any, log: bool = False
    ) -> Tuple[Optional[str], Optional[bool], str]:
        """Route, execute, and return (processor, success, routing_mode)."""
        processor, routing_mode = self._route_request_with_mode()
        if processor is None:
            if log:
                claude_failed_counter, gpt_failed_counter = self.get_counters()
                print(
                    f"request={request} routing_mode={routing_mode} processor=error "
                    f"claude_failed_counter={claude_failed_counter} "
                    f"gpt_failed_counter={gpt_failed_counter}"
                )
            return None, None, routing_mode

        success = self.perform_request(request, processor)
        if log:
            claude_failed_counter, gpt_failed_counter = self.get_counters()
            print(
                f"request={request} routing_mode={routing_mode} "
                f"processor={processor} success={success} "
                f"claude_failed_counter={claude_failed_counter} "
                f"gpt_failed_counter={gpt_failed_counter}"
            )
        return processor, success, routing_mode

    def update_request_failed_counters(self, success: bool, processor: str) -> None:
        """Atomically update the failure streak counter for the given processor."""
        with self._lock:
            if processor == self.CLAUDE:
                if success:
                    self._claude_failed_counter = 0
                else:
                    self._claude_failed_counter += 1
            elif processor == self.GPT:
                if success:
                    self._gpt_failed_counter = 0
                else:
                    self._gpt_failed_counter += 1
            else:
                raise ValueError(f"Unsupported processor: {processor}")

    def get_counters(self) -> tuple[int, int]:
        """Thread-safe read of counters for observability/testing."""
        with self._lock:
            return self._claude_failed_counter, self._gpt_failed_counter

    @staticmethod
    def _default_request_performer(request: Any, processor: str) -> bool:
        """Placeholder performer: success when random > 0.5."""
        _ = request, processor
        return random.random() > 0.9


def main() -> None:
    requests = [f"request-{i}" for i in range(20)]
    x = 5
    y = 5

    router = LLMRequestRouter(x_consecutive_claude_failures=x, y_consecutive_gpt_failures=y)
    for request_item in requests:
        router.process_request(request_item)


if __name__ == "__main__":
    main()

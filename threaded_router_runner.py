from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import random
from typing import Any, Optional, Tuple

from llm_router import LLMRequestRouter


def _run_scenario(
    name: str,
    total_requests: int,
    workers: int,
    router: LLMRequestRouter,
) -> dict:
    stats: Counter = Counter()
    invalid_routing = 0

    def _task(idx: int) -> Tuple[Optional[str], Optional[bool], str]:
        return router.process_request_with_result(f"{name}-{idx}", log=False)

    with ThreadPoolExecutor(max_workers=workers) as executor:
        for processor, success, mode in executor.map(_task, range(total_requests)):
            stats[f"mode.{mode}.total"] += 1

            if processor is None:
                stats["processor.error"] += 1
                stats[f"mode.{mode}.processor.error"] += 1
            else:
                stats[f"processor.{processor}"] += 1
                stats[f"mode.{mode}.processor.{processor}"] += 1
                if success:
                    stats[f"success.{processor}"] += 1
                else:
                    stats[f"failure.{processor}"] += 1

            # Routing invariants by mode.
            if mode == "normal" and processor != LLMRequestRouter.CLAUDE:
                invalid_routing += 1
            elif mode == "claude_down_only" and processor not in (
                LLMRequestRouter.CLAUDE,
                LLMRequestRouter.GPT,
            ):
                invalid_routing += 1
            elif mode == "both_down" and processor not in (
                None,
                LLMRequestRouter.CLAUDE,
                LLMRequestRouter.GPT,
            ):
                invalid_routing += 1

    claude_failed_counter, gpt_failed_counter = router.get_counters()
    total_recorded = (
        stats["processor.claude"] + stats["processor.gpt"] + stats["processor.error"]
    )

    return {
        "name": name,
        "total_requests": total_requests,
        "workers": workers,
        "stats": stats,
        "invalid_routing": invalid_routing,
        "final_counters": (claude_failed_counter, gpt_failed_counter),
        "total_recorded": total_recorded,
    }


def _print_scenario_summary(result: dict) -> None:
    stats: Counter = result["stats"]
    total_requests = result["total_requests"]

    mode_normal = stats["mode.normal.total"]
    mode_claude_down_only = stats["mode.claude_down_only.total"]
    mode_both_down = stats["mode.both_down.total"]

    processor_claude = stats["processor.claude"]
    processor_gpt = stats["processor.gpt"]
    processor_error = stats["processor.error"]

    print("")
    print(f"=== Scenario: {result['name']} ===")
    print(f"Requests: {total_requests}, workers: {result['workers']}")
    print(
        "Mode counts -> "
        f"normal={mode_normal}, "
        f"claude_down_only={mode_claude_down_only}, "
        f"both_down={mode_both_down}"
    )
    print(
        "Processor counts -> "
        f"claude={processor_claude}, "
        f"gpt={processor_gpt}, "
        f"error={processor_error}"
    )
    print(
        "Outcome counts -> "
        f"claude_success={stats['success.claude']}, "
        f"claude_failure={stats['failure.claude']}, "
        f"gpt_success={stats['success.gpt']}, "
        f"gpt_failure={stats['failure.gpt']}"
    )
    print(
        "Final failure counters -> "
        f"claude_failed_counter={result['final_counters'][0]}, "
        f"gpt_failed_counter={result['final_counters'][1]}"
    )

    # Generic safety checks.
    checks = []
    checks.append(
        (
            result["total_recorded"] == total_requests,
            "all requests accounted for",
        )
    )
    checks.append((result["invalid_routing"] == 0, "routing invariants hold"))

    # Optional distribution checks if there are enough samples.
    if mode_claude_down_only >= 500:
        claude_down_only_claude = stats["mode.claude_down_only.processor.claude"]
        observed_claude_ratio = claude_down_only_claude / max(
            1, mode_claude_down_only
        )
        checks.append(
            (
                0.02 <= observed_claude_ratio <= 0.08,
                "claude-down-only claude ratio close to target 5%",
            )
        )

    if mode_both_down >= 500:
        both_down_total = mode_both_down
        both_down_error_ratio = stats["mode.both_down.processor.error"] / max(
            1, both_down_total
        )
        checks.append(
            (
                0.80 <= both_down_error_ratio <= 0.98,
                "both-down error ratio close to target 90%",
            )
        )

    passed = 0
    for ok, label in checks:
        print(f"[{'PASS' if ok else 'FAIL'}] {label}")
        if ok:
            passed += 1

    print(f"Checks passed: {passed}/{len(checks)}")


def main() -> None:
    total_requests = 20_000
    workers = 24

    # Scenario A: Claude is less reliable, GPT is more reliable.
    # Expected behavior: occasional claude_down_only periods and mixed outcomes.
    router_a = LLMRequestRouter(
        x_consecutive_claude_failures=5,
        y_consecutive_gpt_failures=5,
        performer=lambda _request, processor: random.random()
        < (0.35 if processor == LLMRequestRouter.CLAUDE else 0.80),
    )
    result_a = _run_scenario(
        name="realistic_mixed_reliability",
        total_requests=total_requests // 2,
        workers=workers,
        router=router_a,
    )

    # Scenario B: Both are somewhat unreliable, Claude worse than GPT.
    # Expected behavior: some both_down windows, but with recoveries too.
    router_b = LLMRequestRouter(
        x_consecutive_claude_failures=5,
        y_consecutive_gpt_failures=5,
        performer=lambda _request, processor: random.random()
        < (0.25 if processor == LLMRequestRouter.CLAUDE else 0.45),
    )
    result_b = _run_scenario(
        name="realistic_degraded_with_recovery",
        total_requests=total_requests // 2,
        workers=workers,
        router=router_b,
    )

    _print_scenario_summary(result_a)
    _print_scenario_summary(result_b)


if __name__ == "__main__":
    main()

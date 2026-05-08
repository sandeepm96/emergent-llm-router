# LLM Request Router (Claude/GPT)

Thread-safe Python request routing simulation with failure-streak based failover:

- Primary: `claude`
- Secondary: `gpt`
- If Claude fails `X` times consecutively: route `95%` to GPT, `5%` to Claude.
- If GPT also fails `Y` times consecutively: route `90%` to error, `5%` GPT, `5%` Claude.

The project includes:

- `llm_router.py`: Router class and per-request execution flow.
- `threaded_router_runner.py`: Multi-thread stress runner with routing summary stats and checks.
- `requirements`: original problem notes.

## How It Works

`LLMRequestRouter` maintains two failure counters:

- `claude_failed_counter`
- `gpt_failed_counter`

All counter reads/writes are protected by a lock for thread safety:

- Counter updates (`+1` / reset to `0`) are atomic.
- Routing reads a consistent snapshot of both counters.

## Scripts

### 1) Run simple request flow

```bash
python3 llm_router.py
```

This prints per-request logs:

- request id
- routing mode (`normal`, `claude_down_only`, `both_down`)
- selected processor (`claude`, `gpt`, or `error`)
- success/failure
- current counters

### 2) Run multithreaded routing checks (20k requests total)

```bash
python3 threaded_router_runner.py
```

Current default:

- total requests: `20,000`
- threads: `24`
- two scenarios (`10,000` requests each):
  - `realistic_mixed_reliability`
  - `realistic_degraded_with_recovery`

The runner prints:

- mode counts
- processor counts
- outcome counts
- final failure counters
- invariant checks and distribution sanity checks

## Example Runner Output

Sample run from this repo:

```text
=== Scenario: realistic_mixed_reliability ===
Requests: 10000, workers: 24
Mode counts -> normal=2771, claude_down_only=7216, both_down=13
Processor counts -> claude=3112, gpt=6878, error=10
Outcome counts -> claude_success=1069, claude_failure=2043, gpt_success=5509, gpt_failure=1369
Final failure counters -> claude_failed_counter=9, gpt_failed_counter=0
[PASS] all requests accounted for
[PASS] routing invariants hold
[PASS] claude-down-only claude ratio close to target 5%
Checks passed: 3/3

=== Scenario: realistic_degraded_with_recovery ===
Requests: 10000, workers: 24
Mode counts -> normal=1580, claude_down_only=4283, both_down=4137
Processor counts -> claude=2028, gpt=4257, error=3715
Outcome counts -> claude_success=504, claude_failure=1524, gpt_success=1933, gpt_failure=2324
Final failure counters -> claude_failed_counter=7, gpt_failed_counter=1
[PASS] all requests accounted for
[PASS] routing invariants hold
[PASS] claude-down-only claude ratio close to target 5%
[PASS] both-down error ratio close to target 90%
Checks passed: 4/4
```

## Notes

- Uses only Python standard library.
- Type hints are compatible with Python versions that do not support `X | None` syntax.
- Randomized runs are non-deterministic, so exact numbers vary per execution.

# TickRTL latency-contract convention (v1)

Every TickRTL task specification carries a **Timing contract** block written
against the definitions below. The testbench for the task implements exactly
these definitions, so a design that follows the contract passes and a design
that does not, fails. Nothing is left to interpretation.

## 1. Clocking and reset
- One clock `clk`. All inputs are driven by the testbench 1 ns after a rising
  edge and are stable before the next rising edge. The DUT samples inputs at the
  rising edge.
- Reset is synchronous and active-low (`rst_n`). While `rst_n = 0` no input is
  accepted and every `*_valid` output must be 0.
- Reset cycles never count toward latency. Latency is always measured from the
  accept edge (section 2), and nothing is accepted during reset.

## 2. Accept edge and latency
- **Accept edge**: the rising edge at which the DUT samples an input that the
  task defines as "accepted" (for example `in_valid = 1`). The task states which
  input event is the *triggering* event (for example, the last byte of a header).
- **Latency L** is the number of rising edges, counting the accept edge as
  edge 1, after which the output is first visible.
  - L = 0: purely combinational (output follows input in the same cycle).
  - L = 1: output is visible immediately after the accept edge (one register).
  - L = 2: output is visible after the following edge (two register stages).
- The testbench observes outputs 2 ns after each rising edge. Visible "after
  edge N" therefore means observed at edge N + 2 ns.
- Contracts require **exact** latency. Earlier or later is a violation.

## 3. Output validity and hold
- Unless the task says otherwise, a `*_valid` output is a **single-cycle pulse**
  (exactly one cycle high per accepted event).
- Data outputs are only required to be correct in the cycle where the matching
  `*_valid` is 1. In other cycles they are don't-care.
- If a task needs "hold until acknowledged", it says so and names the ack signal.

## 4. Throughput (initiation interval, II)
- **II = 1**: a new input event may be accepted on every cycle with no stall, and
  the fixed latency L applies to every one of them (outputs may overlap).
- Tasks that need a bubble or back-pressure say so and give the II explicitly.

## 5. Simultaneous and undefined events
- If two events can occur in the same cycle, the task states which one wins.
- Input combinations the task calls "not tested" are never driven by the
  testbench, so the design may do anything with them.

## 6. Verdict lines printed by every TickRTL testbench
```
FUNC PASS | FUNC FAIL     all outputs correct and in the right order
LATENCY PASS | LATENCY FAIL   every output appeared at exactly the contracted L
ALL TESTS PASSED          printed only if FUNC and LATENCY both pass
```
`FUNC` is judged tolerantly on *when* an output appears (it accepts a late
output, up to 4 extra cycles) so that a functionally correct design with the
wrong latency is reported as `FUNC PASS` + `LATENCY FAIL`. That separation gives
two metrics: functional pass rate, and exact latency compliance.
`ALL TESTS PASSED` is the string FinHardBench's `eval_pipeline.py` looks for, so
TickRTL tasks can be scored with the same script.

## 7. Task folder layout (same as FinHardBench)
```
bench/<TASK>/design_description.txt   module name, parameters, ports, functional
                                      spec, Timing contract
bench/<TASK>/golden.v                 reference implementation
bench/<TASK>/testbench.v              self-checking testbench
```
The prompt given to a model is a fixed instruction line plus
`design_description.txt` only, so the description must contain everything the
model needs: exact module name, ports, and the Timing contract.

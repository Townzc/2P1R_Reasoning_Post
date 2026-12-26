# C1 MATH validation publication check

At 10:27:58 UTC on December 26 the evidence packager stopped after scoring Llama Instruct L at 1e-6 on draw 20261203. A generated answer to a probability question described the choices for each character of a password. The heading ended in a colon and introduced a list of counts. The scanner treated the heading as a credential assignment. Inspection of the question and the complete answer confirmed that the match was part of the mathematical explanation.

The original fit, generation, validation count, test labels, output tokens, text, timings, weights and stop record are retained. The next registered P fit began at 10:31:17 UTC while this publication was being checked. The interval from the stop event to the next training event was 199 seconds. The original scoring and training programs and the release binding remain unchanged. The L weights require the usual M1, remote verification and publication receipts before retirement.

## Reproduction

The [one-shot check](../../../../operations/p012/a11_addendum9_math_heading.py) checks the original evidence implementation, run ID, full 500-row validation stream, row 131, question ID, full answer, exact heading and the position of the only scanner match. Any other finding or changed input goes through the original rejection path. The same check applies when packaging, checking the publication locally and reconstructing the evidence for the host receipt. It leaves the emitted bytes unchanged.

[Verified digests](MATH_HEADING_CHECK.json) · [Negative and restoration tests](../../../../tests/test_p012_a11_addendum9_math_heading.py)

The CPU suite passed all 69 tests. It covers the publication check, C1 queue, evidence, closeout, inventory reconciliation, rule E, dispatch, measurement conditions and standby handling. The operational check is pending independent review.

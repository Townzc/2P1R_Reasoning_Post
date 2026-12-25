# T3 scoring contract

Frozen before the first full Inkling sample. Decision `68dd15fc7` accepts the pilot at `e105faec2`. The pilot remains a format and termination check only. No pilot evaluation answer enters these statistics.

1. Score exactly the [1,000 registered MATH questions and seeds](../amendment11_addendum11_review_v1/EVALUATION.json). The primary answer is the last boxed expression in the complete decoded model output, including thinking. Use the existing MATH scorer. An incomplete last box or no extractable answer scores zero. A truncated response can still score correctly. A missing provider response blocks publication.
2. A finished response requires the SDK stop reason and final token 200006 together. A stop without that token is unfinished. Conditional accuracy uses that cell's own finished count and is undefined at zero. Report finish rate, extraction rate and mean completion length over all 1,000 questions. Length counts all returned tokens including any stop.
3. Also score the last box in explicit Inkling text spans beginning with 200004. Each span ends at the next special token or the end of output. Join multiple spans in order with newlines. Untagged material and thinking remain in the primary score only. The body-only denominator is also 1,000.
4. After both seeds are complete, compare the full and body-only decisions for T3-a, T3-c and T3-d using exact counts. Report both sets of decisions and identify changes. No post-hoc filtering.

[Scorer](../../../operations/p012/a11_addendum11_t3_scoring.py) · [CPU tests](../../../tests/test_p012_a11_addendum11_t3_scoring.py)

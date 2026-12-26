# What the first-box check counted in thinking L, seed 17

This diagnostic follows the [frozen first-box definition](../README.md). It was added after the score was observed. The first boxed expression appears in 820 of the 1,000 stored responses. In 760 of those responses the box is empty. Of the 60 responses with a nonempty first box, 54 answer the question correctly. The reported first-box accuracy uses all 1,000 questions, giving **5.4%**.

| First occurrence in the full output | Empty | Nonempty |
|---|---:|---:|
| Before the first content marker | 610 | 21 |
| No content marker anywhere | 150 | 3 |
| After the first content marker | 0 | 36 |
| Total | 760 | 60 |

Another 180 responses have no boxed opener. There are no unclosed first boxes. A content marker is token 200004. The row flag in_body denotes an opener after the first such marker and does not replace the registered body-only parser.

The registered last-box score is **691/1,000**. Among the 760 responses with an empty first box, 636 have a correct last box. The body-only score is **643/1,000**. All 643 body-only hits are also full-output hits. Of the 691 full-output hits, 47 reached the length cap.

The [position flags](FIRST_BOX.jsonl) join to [the descriptive flags](FLAGS.jsonl) and [the primary observations](../../amendment11_addendum11_t3_results_v1/t3_thinking_l_s17/OBSERVATIONS.jsonl) on question ID and completion digest. The [recount](FIRST_BOX_COUNTS.json) used the same saved responses twice, with an independent brace parser and no service calls. The primary scores, decisions and admission rules are unchanged.

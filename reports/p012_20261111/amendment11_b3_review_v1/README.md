# A11 B3 LogiQA full-SFT adapter prereview

The adapter verifies each private training line against the accepted A10 line hashes and reuses the private 1,572-question test file and the original A9 300-question pilot in their frozen order. The two small students use the C1 snapshots, their registered family templates and the A10 question text. The request seed is 17 + row for the 4,096-token greedy test and 9,000 + 8 × row + draw for the pilot. Pilot draws inherit the A9 2,048-token cap and temperature 0.7. The original final-box letter scorer labels all draws. All runtime files are private. The public review packet contains code, aggregate lengths and hashes.

The screen checks all three conditions, including the teacher-qualified subset from the original 9B eight-draw labels. Full SFT calls the same local LLaMA-Factory launcher proposed for B0, with main-grid training arguments and the owner-approved 4,352-token training cap from Addendum 1. L/R share the exact A10 512-by-1 file. S2/S4 require a paired P minus L result from the registered bootstrap, computed in the registered analysis environment. Claude accepted the screening path and conditional full-SFT path at `bdb20e9c`. B3 remains after B1.

| Training arm | Qwen rows over 4,096 | Llama rows over 4,096 | Qwen maximum | Llama maximum |
|---|---:|---:|---:|---:|
| L, R | 0 | 0 | 4,080 | 4,070 |
| P | 3 | 2 | 4,220 | 4,210 |
| S2 | 5 | 4 | 4,227 | 4,217 |
| S4 | 4 | 4 | 4,227 | 4,217 |

These counts use the A10 line bytes and separate LF source and target encodings, including the assistant terminator. On December 2 the owner selected Addendum 1 option A. All B3 training arms use a 4,352-token cutoff. ADDENDUM1_LENGTHS.jsonl binds the same source hashes and records zero rows above the approved cutoff for both families across the four distinct files used by the five B3 arms. L and R share one file. The original maximum is 4,227 tokens. The test-generation cap is 4,096 and the pilot cap is 2,048. The screening and conditional P-minus-L gates still apply.

# T3 decision correction before formal student evaluation

Use [the analysis module](../../../operations/p012/a11_addendum11_t3_analysis.py) for every formal decision. T3-c is true when the mean concise R minus L over seeds 17 and 29 is **at most −3 percentage points**. The old sensitivity function is superseded. Teacher generation was already in progress so its pinned scorer and plan remain byte-identical. The per-response labels and per-cell denominators are unchanged.

[Check results](ANALYSIS_CHECK.json) include the original checker output. Its fixed target field identifies the frozen answer scorer. The source digests also identify the new decision function. All 3,000 synthetic answers and 8,000 decision comparisons passed. The [unit tests](../../../tests/test_p012_a11_addendum11_t3_scoring.py) check both sides of −3 and equality.

To reproduce in the pilot environment, read the reviewed checker at dc6f3f26c and bind its system under test to the new analysis module. No checker logic or expected values change.

~~~python
from pathlib import Path
import subprocess
from operations.p012 import a11_addendum11_t3_analysis as analysis
from operations.p012 import a11_addendum11_t3_scoring as frozen

source = subprocess.check_output(["git", "show", "dc6f3f26c:audit/claude/20261225h/check_a11_t3_scoring.py"])
namespace = {"__name__": "checker"}
exec(compile(source, "check_a11_t3_scoring.py", "exec"), namespace)
assert namespace["s"] is frozen and analysis.label is frozen.label and analysis.aggregate is frozen.aggregate
namespace["s"] = analysis
namespace["main"](Path("CHECK_ANALYSIS.json"))
~~~

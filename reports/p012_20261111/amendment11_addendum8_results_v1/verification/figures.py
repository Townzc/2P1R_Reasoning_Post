"""Recreate the report figures from the released numerical tables with Python 3.

Run from the repository root. No arguments checks the published SVG files.
Use --output DIR to write copies to a separate directory.
"""
import argparse
from hashlib import sha256
import json
from math import ceil, floor, isclose, isfinite
from pathlib import Path
from xml.etree import ElementTree as ET

BASE = Path("reports/p012_20261111/amendment11_addendum8_results_v1")
INK, SUB, FAINT, RULE = "#162c42", "#475d70", "#dbe3e9", "#93a5b2"
BLUE, RUST, JADE = "#135fa5", "#b34724", "#01786a"
LLAMA, QWEN = "llama_instruct", "qwen_instruct"
EPOCHS = ("2", "4", "8", "16")
SERIES = (
    ("gsm8k", LLAMA, "Llama 1B Instruct", "GSM8K", BLUE),
    ("gsm8k", "llama_base", "Llama 1B base", "GSM8K", BLUE),
    ("gsm8k", QWEN, "Qwen 1.5B Instruct", "GSM8K", BLUE),
    ("math", LLAMA, "Llama 1B Instruct", "MATH", RUST),
    ("math", QWEN, "Qwen 1.5B Instruct", "MATH", RUST),
    ("logiqa", QWEN, "Qwen 1.5B Instruct", "LogiQA", JADE),
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def fmt(x):
    require(isfinite(x), "non-finite coordinate")
    return f"{x:.3f}".rstrip("0").rstrip(".")


def signed(value):
    return f"{value:+g}".replace("-", "−") if value else "0"


class Plot:
    """Only literals, text and basic SVG geometry. No scripts or linked assets."""
    def __init__(self, w, h, title, detail):
        self.root = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", width=str(w), height=str(h),
                               viewBox=f"0 0 {w} {h}", role="img")
        ET.SubElement(self.root, "title").text = title
        ET.SubElement(self.root, "desc").text = detail
        self.rect(0, 0, w, h, "#ffffff")

    def rect(self, x, y, w, h, fill):
        ET.SubElement(self.root, "rect", x=fmt(x), y=fmt(y), width=fmt(w), height=fmt(h), fill=fill)

    def line(self, x, y, xx, yy, color=RULE, width=1):
        ET.SubElement(self.root, "line", x1=fmt(x), y1=fmt(y), x2=fmt(xx), y2=fmt(yy),
                      stroke=color, **{"stroke-width": fmt(width)})

    def text(self, x, y, value, size=18, color=INK, weight=400, anchor="start"):
        props = {"font-family": "Arial, Helvetica, sans-serif", "font-size": str(size),
                 "font-weight": str(weight), "text-anchor": anchor}
        ET.SubElement(self.root, "text", x=fmt(x), y=fmt(y), fill=color, **props).text = str(value)

    def dot(self, x, y, color, solid=True, r=6):
        ET.SubElement(self.root, "circle", cx=fmt(x), cy=fmt(y), r=fmt(r),
                      fill=color if solid else "#ffffff", stroke=color, **{"stroke-width": "2.5"})

    def render(self):
        ET.indent(self.root, space="  ")
        return ET.tostring(self.root, encoding="utf-8") + b"\n"


def epochs(doc):
    require(doc["block"] == "e2_combined" and doc["seed"] == 17, "E2 version")
    require(tuple(map(str, doc["epochs"])) == EPOCHS, "E2 doses")
    rows, deltas = [], []
    for key, model, student, name, color in SERIES:
        row = doc["tables"][key][model]
        scores = [row["accuracy_pct"][t] for t in EPOCHS]
        n = {"gsm8k": 1319, "math": 5000, "logiqa": 1572}[key]
        require(row["questions"] == n and row["seed"] == 17, "E2 sample")
        for t, value in zip(EPOCHS, scores):
            require(0 <= value <= 100 and isclose(value, row["correct"][t]*100/n, abs_tol=1e-10),
                    "E2 score and count differ")
            deltas.append(value - scores[0])
        rows.append((name, student, color, f"{row['rate']:.0e}".replace("e-0", "e-"), scores))
    low = min(-5, 5*floor(min(deltas)/5))
    high = max(5, 5*ceil(max(deltas)/5))
    title = "What changes when the same 512 questions are repeated?"
    detail = "Greedy accuracy at 2, 4, 8 and 16 epochs. " + " ".join(
        f"{task}, {student} at {rate}: " + ", ".join(f"{x:.2f}%" for x in acc) + "."
        for task, student, _, rate, acc in rows)
    p = Plot(1280, 872, title, detail)
    p.text(38, 47, title, 31, INK, 700)
    p.text(39, 82, "Labels show accuracy (%). Height shows the change from 2 epochs in percentage points.", 20, SUB)
    p.dot(981, 75, INK, False, 5)
    p.text(994, 81, "Prior", 18, SUB)
    p.dot(1074, 75, INK, True, 5)
    p.text(1088, 81, "New", 18, SUB)
    p.text(1242, 81, "Seed 17", 18, SUB, 400, "end")
    p.line(38, 105, 1242, 105, RULE, 1.5)
    for i, (task, student, color, rate, scores) in enumerate(rows):
        left, top = 38 + 411*(i % 3), 143 + 344*(i//3)
        p.text(left, top, task, 21, color, 700)
        p.text(left + 98, top, student, 20, INK, 700)
        p.text(left + 379, top, rate, 17, SUB, 400, "end")
        p.text(left, top + 34, "Δ pp", 15, SUB)
        def y(v):
            return top + 55 + 181*(high - v)/(high - low)
        for v in range(low, high + 1, 5):
            p.text(left + 29, y(v) + 5, signed(v), 16, SUB, 400, "end")
            p.line(left + 44, y(v), left + 379, y(v), RULE if v == 0 else FAINT, 1.6 if v == 0 else 1)
        xs = [left + 73 + ix*92 for ix in range(4)]
        ys = [y(s - scores[0]) for s in scores]
        for j in range(3):
            p.line(xs[j], ys[j], xs[j+1], ys[j+1], color, 3.2)
        for j, (epoch, x, yy, score) in enumerate(zip(EPOCHS, xs, ys, scores)):
            p.dot(x, yy, color, j in (1, 2))
            center = yy - 21 if score >= scores[0] - 0.5 else yy + 23
            p.rect(x - 29, center - 12, 58, 23, "#ffffff")
            p.text(x, center + 6, f"{score:.2f}", 18, color, 700, "middle")
            p.text(x, top + 292, epoch, 17, SUB, 400, "middle")
        p.text(left, top + 292, "Epochs", 15, SUB)
    p.line(38, 809, 1242, 809, RULE, 1.5)
    p.text(38, 847, "All panels use the same vertical scale. Each panel holds the training file and learning rate fixed.", 18, SUB)
    p.text(1242, 847, "LogiQA uses strict scoring.", 18, SUB, 400, "end")
    return p.render()


def contrast_rows(doc):
    for model, label in [(LLAMA, "Llama 1B"), (QWEN, "Qwen 1.5B")]:
        yield "MATH", label, "17 + 29", RUST, doc["m2"]["models"][model]
    for model, label in [("qwen_05b_instruct", "Qwen 0.5B"), (QWEN, "Qwen 1.5B"), ("qwen_3b_instruct", "Qwen 3B")]:
        yield "GSM8K", label, "17", BLUE, doc["s5"]["models"][model]["greedy"]
    yield "LogiQA", "Llama 1B", "17", JADE, doc["l2"]["metrics"]["strict"]["seed17"]


def contrasts(doc):
    rows, limits, detail = [], [], []
    for task, student, seeds, color, view in contrast_rows(doc):
        points = []
        for right in ("R", "L"):
            item = view["crossfit_contrasts"]["P_minus_" + right]
            lo, val, hi = [item[key] for key in ("lower95_pp", "delta_pp", "upper95_pp")]
            p_acc, other = [view["arms"][a]["crossfit_accuracy_pct"] for a in ("P", right)]
            require(isclose(val, p_acc - other, abs_tol=1e-9), "contrast and accuracies differ")
            require(-100 <= lo <= hi <= 100 and -100 <= val <= 100, "invalid difference")
            limits.extend((lo, val, hi))
            points.append((lo, val, hi))
            detail.append(f"{task} {student} P minus {right} {val:+.2f} pp, 95% CI [{lo:+.2f}, {hi:+.2f}].")
        rows.append((task, student, seeds, color, points))
    step = 5 if max(limits) - min(limits) <= 32 else 10
    left = step*floor((min(-3, min(limits)) - 0.5)/step)
    right = step*ceil((max(3, max(limits)) + 0.5)/step)
    title = "Accuracy with 4,096 versus 512 training questions"
    p = Plot(1280, 678, title, " ".join(detail))
    p.text(38, 48, title, 32, INK, 700)
    p.text(39, 83, "Greedy differences in percentage points, with paired 95% intervals. Positive values favor 4,096 questions.", 20, SUB)
    p.line(38, 107, 1242, 107, RULE, 1.5)
    for start, name in [(38, "Task"), (145, "Student"), (276, "Seed")]:
        p.text(start, 155, name, 18, SUB, 700)
    for row, (task, student, seed, ink, _) in enumerate(rows):
        y = 207 + row*55
        p.text(38, y + 6, task, 19, ink, 700)
        p.text(145, y + 6, student, 18, INK, 700)
        p.text(276, y + 6, seed, 17, SUB)
        if row in (1, 4):
            p.line(38, y+27.5, 1242, y+27.5, FAINT)
    for j, caption in enumerate(("P − R     Equal training steps", "P − L     Equal epochs")):
        x0, w = 380 + j*455, 322
        def x(value):
            return x0 + w*(value-left)/(right-left)
        p.text(x0, 155, caption, 21, INK, 700)
        p.text(x0 + w + 77, 155, "Δ pp", 17, SUB, 700, "end")
        p.rect(x(-3), 180, x(3)-x(-3), 330, "#eaf0f4")
        for tick in range(left, right+1, step):
            p.line(x(tick), 180, x(tick), 510, RULE if not tick else FAINT, 1.8 if not tick else 1)
            p.text(x(tick), 538, signed(tick), 17, SUB, 400, "middle")
        for i, (_, _, _, ink, points) in enumerate(rows):
            lo, val, hi = points[j]
            y = 207 + i*55
            p.line(x(lo), y, x(hi), y, ink, 3.2)
            for lim in (lo, hi):
                p.line(x(lim), y-7, x(lim), y+7, ink, 2.4)
            p.dot(x(val), y, ink, True, 5)
            p.text(x0+w+77, y+6, f"{val:+.2f}".replace("-", "−"), 19, ink, 700, "end")
    p.line(38, 564, 1242, 564, RULE, 1.5)
    p.text(38, 598, "P trains on 4,096 questions for 2 epochs. R and L train on 512 questions for 16 and 2 epochs respectively.", 18, SUB)
    p.text(38, 628, "Shading spans ±3 points. Learning rates are selected on the opposite fold. All students are instruction-tuned.", 18, SUB)
    p.text(38, 658, "GSM8K at 1.5B uses H4. LogiQA uses strict scoring. The accompanying tables give exact intervals and decisions.", 18, SUB)
    return p.render()


def build(base):
    files = {}
    for source, target, draw in [("e2_combined/ANALYSIS.json", "e2_combined/EPOCHS.svg", epochs),
                                 ("ANALYSIS.json", "CONTRASTS.svg", contrasts)]:
        if not (base / source).is_file():
            continue
        doc = json.loads((base / source).read_bytes())
        if draw is contrasts and not all("predictions" in doc.get(block, {}) for block in ("m2", "s5", "l2")):
            continue
        files[target] = draw(doc)
    return files


def validate(payload):
    require(b"<!" not in payload and b"<?" not in payload, "invalid markup")
    root = ET.fromstring(payload)
    allowed = {"svg", "title", "desc", "rect", "circle", "line", "text"}
    attrs = {"width", "height", "viewBox", "role", "x", "y", "fill", "cx", "cy", "r", "stroke",
             "stroke-width", "x1", "y1", "x2", "y2", "font-family", "font-size", "font-weight", "text-anchor"}
    for tag in root.iter():
        require(tag.tag.split("}")[-1] in allowed and set(tag.attrib) <= attrs, "invalid SVG element")
        require(all("url(" not in value.lower() for value in tag.attrib.values()), "external asset")


def verify(base, dest=None):
    hashes = {}
    for target, payload in build(base).items():
        validate(payload)
        if dest is None:
            require((base / target).read_bytes() == payload, "figure mismatch " + target)
        else:
            out = dest / target
            out.parent.mkdir(parents=True, exist_ok=True)
            with out.open("xb") as handle:
                handle.write(payload)
        hashes[target] = sha256(payload).hexdigest()
    require(hashes, "no completed figure inputs")
    return hashes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Write copies in a new directory instead of checking")
    print(json.dumps(verify(BASE, parser.parse_args().output), indent=2, sort_keys=True))

"""Offline Addendum 11 review. Read local evidence and write only public numeric artifacts.

Run with --ledger FILE after the T3 journal is complete. The snapshot contains
date_pst, spent_other_usd excluding T3, and remaining_other_usd with separate
non-overlapping estimates for T0/T1/T4/T5. Include T1 P and all T4 validation.
Every estimate excludes authorization holds and the live per-job margin.
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack, closing
from decimal import Decimal, ROUND_CEILING
import json
import math
from pathlib import Path
import sqlite3
import statistics

from operations.p012 import a11_addendum11_pilot as pilot
from operations.p012.a11_addendum11_pilot_data import check, encode, fingerprint, cost
from operations.p012.a11_addendum9_evidence import SENSITIVE

d = pilot.d
DEST = d.source.REPORT/"amendment11_addendum11_review_v1"
DEFAULT_LEDGER = d.BASE/"pilot_review_ledger.json"
D = Decimal
NEW = {
    "T3-a": (60, "Thinking gain is at least 3 pp."),
    "T3-b": (55, "With thinking, L completes fewer than 70% of answers."),
    "T3-c": (70, "Concise gain is at most minus 3 pp."),
    "T3-d": (65, "Thinking gain exceeds concise gain by at least 8 pp."),
    "T3-e": (60, "Long gain is between the thinking and concise gains."),
    "T3-f": (60, "Among completed thinking answers, R beats L by at most 3 pp."),
    "T3-g": (75, "For concise solutions P beats R by at least 3 pp."),
    "T3-h": (50, "With thinking and seed 17, R beats P."),
    "T4-a": (80, "On MATH, 4B L beats R by at least 3 pp at both lower learning rates."),
    "T4-b": (60, "On GSM8K, 4B L beats R by at least 3 pp at both lower learning rates."),
    "T4-c": (80, "On MATH, 4B P exceeds L by at most 3 pp at both lower learning rates."),
    "T5-a": (85, "On GSM8K at seed 29, L beats R by at least 3 pp on both 4B and 9B."),
}
KEPT = {
    "T0-a": (90, "Reach 4,096 eligible long solutions before exhausting the available tasks."),
    "T1-a": (60, "With long solutions the 4B L minus R difference is clear."),
    "T1-b": (65, "The 4B repeat cost decreases by at least 5 pp for long vs concise."),
    "T1-c": (55, "With long solutions the 4B P minus L difference is equivalent."),
    "T1-d": (80, "With long solutions both 4B L and P beat the untuned model on MATH-500."),
    "T1-e": (85, "With concise solutions the 4B L minus R difference is clear."),
}


def predictions():
    return dict(protocol=d.PROTOCOL, scope="Exploratory LoRA only. No pooling with full fine-tuning.",
                gain="R minus L, averaged over seeds 17 and 29 unless stated otherwise.",
                frozen={k:dict(confidence_pct=p,statement=s) for k,(p,s) in NEW.items()},
                retained_from_addendum9={k:dict(confidence_pct=p,statement=s) for k,(p,s) in KEPT.items()},
                cancelled={k:"not run" for k in ("T2-0","T2-a","T2-b")},
                interpretation=[
                    "T3-a and T3-c together support a reversal in the same student, questions and teacher. "
                    "Also require T3-f to attribute the gain mainly to completion.",
                    "If T3-c holds without T3-a, solution type is insufficient. Discuss other setup differences.",
                    "If T3-c fails, describe the limits of the short-solution repeat cost across students.",
                    "If T4-a fails, limit the Qwen3.5 claim and figure to the original rate.",
                    "Each T3 solution type uses one learning rate."])


def evaluation(plan):
    cards = plan["eval_ids"]
    check(len(cards) == len({c["uid"] for c in cards}) == 1000 and
          [c["seed"] for c in cards] == list(range(20261225,20262225)), "Incorrect evaluation design")
    return dict(math_sha256=plan["math_sha256"], selection_seed=20261225,
        order="All MATH-500 in full-test order followed by Random(20261225).sample(other IDs, 500).",
        common_for_all_adapters=True, pilot_scored=False, pilot_first_n=20, metric="one sample per problem",
        reporting=["accuracy","termination","accuracy_given_termination","last_box_extracted","output_length"],
        parameters={k:v for k,v in d.parameters(0).items() if k!="seed"}, questions=cards)


def requests(plan):
    grid = []
    for phase, seed in ((1,17),(2,29),(3,17),(4,29)):
        for kind, arms in (("concise","LRP"),("long","LR"),("thinking","LR")) if phase <= 2 else (("thinking","P"),):
            for arm in arms:
                n, epochs = (4096 if arm == "P" else 512), (16 if arm == "R" else 2)
                grid.append(dict(id=f"t3_{kind}_{arm.lower()}_s{seed}",phase=phase, optional=phase==4,
                                 solution_type=kind, arm=arm, seed=seed, n=n, epochs=epochs,
                                 expected_steps=n*epochs//8, data_key=kind+"_"+str(n)))
    return dict(protocol=d.PROTOCOL, training_admitted=False,
        prereqs=["Independent review of this packet", "Bound training data", "Live ledger and price check at each job"],
        data=dict(source=d.TEACHER, t0_frozen_sha256=plan["solutions_sha256"], order_sha256=d.ORDER_SHA,
          ordered_selection="First 512 mutually accepted parents in T0 order. Keep those exact parents for all L and R. "
                            "Extend concise and thinking separately by 3,584 eligible parents each.",
          stop_after_common_512_until_actual_phase_1_2_costs=True,
          teacher=dict(**{k:v for k,v in d.parameters(0,True).items() if k!="seed"},
                       seed_formula="30000 + 4 * one_based_T0_source_position + one_based_attempt",
                       attempts=4, selection="First eligible output", renderer=plan["teacher_renderer"],
                       eligibility=["Normal stop","Single balanced thinking block including opening in prompt",
                                    "Correct last boxed answer in final text","Full student training sequence <=8192"])),
        student=dict(base_model=d.STUDENT, renderer=plan["student_renderer"], lr=d.LR, rank=32, batch_size=8,
                     train_mlp=True, train_attn=True, train_unembed=True, schedule="cosine", warmup_steps=0,
                     adam=dict(beta1=.9,beta2=.999,eps=1e-8,weight_decay=0,grad_clip_norm=1),
                     loss="All assistant tokens including stop, normalized by supervised tokens in each batch.",
                     retention="Through submission", checkpoints="Final only"),
        evaluation_sha256=fingerprint(evaluation(plan)), untuned_evaluation=True, grid=grid,
        provenance=dict(cookbook_version=d.VERSIONS["tinker-cookbook"],
                        renderer_example="tinker_cookbook/recipes/sl_basic.py",
                        lr_function="tinker_cookbook.hyperparam_utils.get_lr"))


def amount(value):
    check(type(value) in (float,int,str,Decimal), "Non-numeric snapshot value")
    number = D(str(value))
    check(number.is_finite() and number >= 0, "Negative or nonfinite snapshot amount")
    return number


def usd(value):
    return str(value.quantize(D("0.000000001"),rounding=ROUND_CEILING))


def project(phases, other):
    """Phase 4 then 3 are optional. Test 1.5x only on the next job, never the entire plan."""
    base = amount(other)
    total = base
    per_job = []
    for phase, name, price in phases:
        direct = amount(price)
        per_job.append(dict(phase=phase,id=name,forecast_usd=usd(direct),
            projected_total_after_usd=usd(total+direct),
            next_job_with_margin_usd=usd(total+D("1.5")*direct),
            next_job_projected_to_fit=total+D("1.5")*direct <= pilot.GLOBAL))
        total += direct
    # Section 5.5(d) is a total forecast. Per-job margin is checked at actual launch.
    keep = [1,2,3,4]
    for phase in (4,3):
        if total > pilot.GLOBAL:
            total -= sum(x[2] for x in phases if x[0] == phase)
            keep.remove(phase)
    return dict(ordered_forecast=per_job, all_phases_usd=usd(base+sum(x[2] for x in phases)),
                retained_phases=keep if total <= pilot.GLOBAL else [],
                after_optional_cuts_usd=usd(total), fits_first_two=total <= pilot.GLOBAL,
                live_admission_granted=False, next_job_factor="1.5")


def budget(doc, result, plan, accepted, teacher_cost):
    remaining = doc["remaining_other_usd"]
    check(set(remaining) == {"T0","T1","T4","T5"}, "Incomplete non-pilot snapshot")
    snapshot = dict(date_pst=doc["date_pst"], spent_other_usd=usd(amount(doc["spent_other_usd"])),
                    remaining_other_usd={k:usd(amount(v)) for k,v in remaining.items()})
    baseline = amount(doc["spent_other_usd"])+sum(amount(v) for v in remaining.values())
    pilot_cost = amount(result["usage"]["uncached_upper_usd"])
    check(teacher_cost <= pilot_cost <= pilot.CAP and not result["usage"]["unresolved"], "Unsettled pilot cost")
    output = dict(cap_usd="280", pricing=d.PRICING, prices_per_million=d.PRICES,
                  spent_and_forecast_other_usd=usd(baseline), snapshot=snapshot,
                  snapshot_sha256=fingerprint(doc), pilot_usd=usd(pilot_cost), pilot_teacher_usd=usd(teacher_cost),
                  training_admitted=False)
    if not all(result["gates"].values()):
        return dict(**output,status="prerequisite_failed",retained_phases=[])
    n = len(accepted)
    check(45 <= n == result["generation"]["qualified"] <= 64, "Inconsistent eligibility count")
    rates = {k:math.ceil(statistics.mean(row[k]["sequence_tokens"] for row in accepted))
             for k in ("long","concise","thinking")}
    lengths = {k:math.ceil(statistics.mean(r["tokens"] for r in records))
               for k,records in result["evaluation"].items()}
    lengths["long"] = max(lengths.values())
    prefill = sum(c["prefill"] for c in plan["eval_ids"])
    teacher_per_qualified = teacher_cost/n
    phases = [(1,"teacher_common",teacher_per_qualified*(512-n)),
              (1,"untuned",cost("student",prefill,d.LIMIT*1000))]
    for row in requests(plan)["grid"]:
        if row["phase"] == 3:
            phases.append((3,"teacher_extension",teacher_per_qualified*3584))
        key = row["solution_type"]
        price = cost("student",prefill,1000*lengths[key],rates[key]*row["n"]*row["epochs"])
        phases.append((row["phase"],row["id"],price))
    return dict(**output, status="independent_review_pending", **project(phases,baseline+pilot_cost),
                mean_student_train_tokens_ceil=rates, mean_student_eval_tokens_ceil=lengths,
                teacher_per_qualified_usd=usd(teacher_per_qualified),
                assumptions=["Projected training lengths use each accepted parent once, excluding padding repeats.",
                  "The teacher cost per accepted parent includes all unsuccessful attempts.",
                  "Long evaluation uses the larger pilot output mean. The untuned evaluation uses its output cap.",
                  "All 1,000 prompts are charged uncached. Review the live ledger before each training or generation job.",
                  "Group forecasts for teacher generation are ceilings for the admission illustration. "
                  "Actual admission applies to each wave. Phase 3 generation waits for phase 1 and 2 costs."])


def render_record(example, expected_prefix):
    ids, n = example["ids"],example["prefix"]
    check(expected_prefix == ids[:n] and ids[-1] == d.SSTOP and len(ids) <= d.CONTEXT,
          "Unverified prefix or training length")
    value = d.datum(example)
    weights = value.loss_fn_inputs["weights"].data
    check(value.model_input.to_ints() == ids[:-1] and value.loss_fn_inputs["target_tokens"].data == ids[1:]
         and weights == [0.]*(n-1)+[1.]*(len(ids)-n), "Shifted mask changed")
    return dict(sequence_tokens=len(ids), sequence_sha256=fingerprint(ids), target_tokens=len(ids)-n,
                target_sha256=fingerprint(ids[n:]), shifted_weights_sha256=fingerprint(weights),
                end_token=ids[-1],prefix_matches=True)


def render_proof(rows, paired, fmt):
    records = []
    for row, item, teacher_tokens in paired:
        prefix = fmt.prompt(row["problem"])
        long = fmt.training(row["problem"],row["long"])
        checks = {k:render_record(v,prefix) for k,v in (
            ("concise",row["short"]),("long",long),("thinking",item))}
        records.append(dict(uid=row["uid"], source_index=row["index"], teacher_tokens=teacher_tokens,
                            prefix_sha256=fingerprint(prefix), prefix_tokens=len(prefix), **checks))
    return dict(teacher_inputs=len(rows), accepted=len(records), paired=records,
                training_sequence_digests={k:fingerprint([r[k]["sequence_sha256"] for r in records])
                                           for k in ("concise","long","thinking")},
                all_prefixes_and_target_masks_verified=True)


def parse_samples(result, tests, fmt, db):
    from tinker_cookbook.third_party.tml_renderers_compat import tinker_messages_to_message_list
    from tml_renderers.parse_errors import ParseError
    summary = {}
    for kind, group in result["evaluation"].items():
        parsed = []
        for sample, question in zip(group,tests[:20],strict=True):
            key = kind+"_"+str(sample["seed"])
            raw = json.loads(db.execute("SELECT response FROM jobs WHERE id=?",(key,)).fetchone()[0])
            check(fingerprint(raw) == sample["response_sha256"] and question["uid"] == sample["uid"],
                  "Mismatched pilot test stream")
            messages = tinker_messages_to_message_list([dict(role="user",content=question["problem"])])
            _, parser = fmt.student.render_for_completion(messages)
            try:
                out = parser.parse_tokens(raw["tokens"])
                kinds = [type(m.content).__name__ for m in out.messages]
                valid = bool(kinds and kinds[-1]=="ModelEndSampling" and "Text" in kinds)
            except ParseError:
                valid = False
            parsed.append(dict(**sample, parsed_text_and_end=valid))
        summary[kind] = dict(count=len(parsed), normal_stop=sum(r["stopped"] and r["terminal"] for r in parsed),
                             parsed_text_and_end=sum(r["parsed_text_and_end"] for r in parsed),
                             assistant_start=sum(r["assistant_start"] for r in parsed), records=parsed)
    return summary


def replay():
    """Read only the frozen plan and the private journal. Provisioning clients is forbidden."""
    path = pilot.WORK/pilot.JOURNAL
    check(path.is_file() and (pilot.WORK/"RESULT.json").is_file(), "Pilot has not completed")
    plan, fmt, rows, tests = d.prepare()
    plan["runner_sha256"] = d.sha256_file(Path(pilot.__file__))
    check(encode(plan) == (pilot.WORK/"PLAN.json").read_bytes(), "Pilot plan drift")
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db, ExitStack() as stack:
        db.execute("BEGIN")
        journal = pilot.Journal(db,None,stack,plan)
        result = pilot.pilot(journal,fmt,rows,tests)
        result.update(plan_sha256=fingerprint(plan),protocol=d.PROTOCOL,usage=pilot.usage(db),
                      forecast=pilot.forecast(plan,result,journal),training_admitted=False)
        check(encode(result) == (pilot.WORK/"RESULT.json").read_bytes(), "Pilot evidence failed offline replay")
        paired, generation = pilot.generate(journal,fmt,rows)
        check(generation == result["generation"], "Eligibility replay mismatch")
        expected = len(generation["attempts"]) + 21*len(result["training"])
        check(db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == expected, "Unexpected billed call")
        teacher_cost = sum(D(r[0]) for r in db.execute("SELECT actual FROM jobs WHERE kind='teacher'"))
        render = render_proof(rows,paired,fmt)
        render["pilot_samples"] = parse_samples(result,tests,fmt,db)
    return plan,result,render,teacher_cost


def readme(plan, result, render, budget):
    g = result["generation"]
    lines = ["# Addendum 11 T3 pilot for independent review", "",
        "The pilot evaluated response format and termination only. It did not estimate accuracy or launch a full training run.",
        "",f"Of 64 frozen T0 pairs, **{g['qualified']}** passed the generation criteria. Their mean length was "
           f"**{g['mean_teacher_tokens']:.2f} teacher tokens**. The uncached pilot cost upper bound was "
           f"${result['usage']['uncached_upper_usd']} against the $5 cap.", "",
        "The pilot used the first 64 paired T0 rows, with one-based source indices for the four possible seeds. "
        "Every eligibility check used the first successful answer, including both the teacher thinking prefix and returned tokens. "
        "The 8,192-token length limit covers the entire student sequence. Mean length uses the selected teacher completions "
        "without the prompt or terminal token.", "",
        "The student uses the [cookbook training recipe](https://github.com/thinking-machines-lab/tinker-cookbook/blob/v0.9.0/tinker_cookbook/recipes/sl_basic.py) "
        "and its Inkling2 renderer. Each paired training prefix matches the sampling prompt token for token. "
        "All assistant tokens carry loss through token 200006. The same shuffled parent order is used for both pilot fits. "
        "When fewer than 64 qualify, the next seeded permutation fills the last batch.", "",
        "| Pilot adapter | Normal stop with terminal | Parsed text and end | Began with assistant |",
        "|---|---:|---:|---:|"]
    for k, v in render["pilot_samples"].items():
        lines.append(f"| {k} | {v['normal_stop']}/20 | {v['parsed_text_and_end']}/20 | {v['assistant_start']}/20 |")
    lines.extend(["", "Gate (c) requires token-matched training prompts and an observed terminal stop on each adapter. "
                  "The table also reports parsing failures. No accuracy filter was used for these sampled checks.", "",
                  "## Costs and review", "",
                  f"Other work spent and remaining is projected at ${float(budget['spent_and_forecast_other_usd']):.2f}. "
                  "The budget table uses the latest non-overlapping work estimates. The live ledger still checks actual "
                  "charges, outstanding reservations and 1.5 times the next job at admission.", ""])
    if budget["status"] == "prerequisite_failed":
        lines.append("A pilot prerequisite failed. Stop T3 and keep all full-run requests inactive.")
    else:
        lines.extend([f"Projected total with all stages is ${float(budget['all_phases_usd']):.2f}. "
                      f"The forecast retains phases {budget['retained_phases']}.", "",
                      "Before generating teacher data for phase 3, replace phase 1 and 2 estimates with actual charges. "
                      "Full data hashes are pending generation. The pilot hashes identify the reviewed prefix only."])
    if budget.get("fits_first_two"):
        kept = budget["retained_phases"]
        lines += ["", f"The projected aggregate for the retained phases is USD {float(budget['after_optional_cuts_usd']):.2f} "
                     "including the pilot and other registered work. The T1 forecast includes USD 22 for the four "
                     "P jobs conditional on acceptance of the T0 data. T4 includes validation of all six prior samplers.",
                     "", "The schedule retains only rows marked `retained_for_review`. All rows are inactive pending review. "
                     "The budget test removes phase 4 first, followed by phase 3 if needed. "
                     "Predictions for an unrun comparison remain untested.",
                     "", "Please record the decision against the packet commit in `VERDICT_ADDENDUM11.json`."]
    lines.extend(["", "[Official pricing]("+d.PRICING+") · [Pilot evidence](PILOT.json) · "
                  "[Rendering checks](RENDERING.json) · [Evaluation IDs](EVALUATION.json) · [Requests](REQUESTS.json) · "
                  "[Budget](BUDGET.json) · [Predictions](PREDICTIONS.json)",""])
    return "\n".join(lines).encode()


def packet(snapshot):
    plan, result, render, gen_cost = replay()
    forecast = budget(snapshot,result,plan,render["paired"],gen_cost)
    # Keep a digest of the immutable pilot. The new cost sheet replaces the initial
    # conservative estimate, which included temporary reservation holds.
    public = {k:v for k,v in result.items() if k != "forecast"}
    public.update(original_result_sha256=fingerprint(result), independent_review_pending=True,
                  aggregate_forecast="BUDGET.json", training_admitted=False)
    requests_doc = requests(plan)
    for job in requests_doc["grid"]:
        job["retained_for_review"] = job["phase"] in forecast["retained_phases"]
        job["admitted"] = False
    files = {"PLAN.json":encode(plan), "PILOT.json":encode(public), "RENDERING.json":encode(render),
             "REQUESTS.json":encode(requests_doc), "EVALUATION.json":encode(evaluation(plan)),
             "BUDGET.json":encode(forecast), "PREDICTIONS.json":encode(predictions()),
             "README.md":readme(plan,result,render,forecast)}
    sources = [Path(__file__),Path(pilot.__file__),Path(d.__file__),Path(d.old.__file__),
               Path(d.old.__file__).with_name("evaluation.py")]
    bindings = dict(protocol=d.PROTOCOL, code_sha256={f.name:d.sha256_file(f) for f in sources},
                    files_sha256={k:d.sha256(v).hexdigest() for k,v in files.items()})
    files["BINDINGS.json"] = encode(bindings)
    check(all(not SENSITIVE.search(raw) and b"tinker://" not in raw for raw in files.values()), "Unexpected private field")
    return files,forecast


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger",type=Path,default=DEFAULT_LEDGER)
    parser.add_argument("--output",type=Path,default=DEST)
    args = parser.parse_args()
    snapshot = json.loads(args.ledger.read_bytes())
    check(snapshot["date_pst"] == pilot.now().date().isoformat(), "Use a current PST ledger snapshot")
    files, forecast = packet(snapshot)
    args.output.mkdir(parents=True,exist_ok=True)
    for name, raw in files.items():
        out = args.output/name
        if out.exists():
            check(not out.is_symlink() and out.read_bytes() == raw, "Review snapshot already exists with other bytes")
    for name, raw in files.items():
        out = args.output/name
        if not out.exists():
            with out.open("xb") as stream:
                stream.write(raw)
    print(json.dumps(dict(files=len(files), bindings_sha256=d.sha256(files["BINDINGS.json"]).hexdigest(),
                          retained_phases=forecast["retained_phases"],training_admitted=False)))


if __name__ == "__main__":
    main()

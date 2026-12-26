"""Optional offline integration test with the private registered inputs and only synthetic replies.

Run with PYTHONPATH=.:tests in the isolated environment. No provider or billing calls.
"""
from contextlib import redirect_stdout
from io import StringIO
import json
from unittest.mock import patch

from operations.p012 import a11_addendum11_t3_resume as resume
from operations.p012 import a11_addendum11_t3_resume_check as trial
from operations.p012 import a11_addendum11_t3_io as io
from operations.p012.a11_addendum11_pilot_data import check, Stop


def probe():
    from test_p012_a11_addendum11_t3_resume import Recovery, Double, NEW
    with patch.object(io.pilot,"connect",side_effect=AssertionError("provider disabled")):
        bundle=resume.original.data.build()
        jobs=resume.original.check_execution(bundle,resume.ORIGINAL)
    request=jobs[0][trial.REF]
    result={}
    for kind in ("step100","sample500"):
        case=Recovery()
        case.setUp()
        try:
            pair=request,bundle
            first=Double(step=100) if kind=="step100" else Double(samples={500})
            try:
                case.attempt(pair,first,old=True,origin=resume.ORIGINAL)
            except (ConnectionError,Stop):
                pass
            else:
                raise AssertionError("Probe did not interrupt")
            second=Double()
            outcome=case.attempt(pair,second,recover=True,origin=resume.ORIGINAL)
            check(outcome==case.attempt(pair,recover=True,origin=resume.ORIGINAL),"Recovery replay drift")
            rec,trace,obs,report=outcome
            event=report["interruption"]["details"]
            check(len(trace)==128 and len(obs)==1000,"Incomplete replay")
            if kind=="sample500":
                check(second.calls[0]==first.calls[499] and len(second.calls)==489 and not second.updates,
                      "Changed sampling request or repeated training")
            else:
                check(len(event["discarded_steps"])==99 and event["uncertain_step"]["step"]==100,
                      "Wrong interruption position")
            result[kind]=dict(fit_steps=len(trace),observations=len(obs),
                              retained_before=event.get("retained_samples",0),
                              lost=len(event["missing_samples"]),discarded_steps=len(event["discarded_steps"]),
                              uncertain_step=(event["uncertain_step"] or {}).get("step"),
                              replacement_steps=len(second.updates),additional_submissions=len(second.calls),
                              extra_uncached_usd=rec["interruption_uncached_upper_usd"],same_replay=True)
            if kind=="sample500":
                with patch.object(io.pilot,"connect",return_value=Double()):
                    check_result=trial.one_pass(bundle,request,trace,"b"*40,NEW,live=True)
                check(check_result==trial.one_pass(bundle,request,trace,"b"*40,NEW),"Trial replay drift")
                result["synthetic_trial"]=json.loads(check_result["RESULT.json"])["comparison"]
        finally:
            case.doCleanups()
    return result


if __name__=="__main__":
    with redirect_stdout(StringIO()):
        result=probe()
    print(json.dumps(result,sort_keys=True,separators=(",",":")))

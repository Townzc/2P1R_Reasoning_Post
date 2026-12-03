import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

ROUTER = Path("/p012/route-single-card/operations/p012/a11_single_gpu.py")
PYTHON = "/root/p012-a11-envs/train/bin/python"
TR_SHA = "9df9050d88ada3e4e1c41b5bfe5b9fce0752f3c11cafa30c351804f59c802cdc"

def load_router():
    spec = importlib.util.spec_from_file_location("a11_single_gpu",ROUTER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def boundary(phase):
    router=load_router()
    sys.path.insert(0, str(Path.cwd()))
    from experiments.p012 import local_b0, a11_grid as grid
    with tempfile.TemporaryDirectory() as tmp:
        proof={}
        last=[]
        def record(work, kind, command, device, role):
            last.append(dict(kind=kind, command=command, device=device, role=role))
        local_b0.launch=record
        def stop(arm, args, run, git):
            assert arm.device==0 and git["git_head"]==router.SCIENCE and git["git_status_porcelain"]==""
            assert args.seed==router.SEEDS[arm.name]
            if phase=="train":
                assert local_b0.launch is record and grid.train is local_b0.train
                proof["original_train_callable"]=grid.train.__module__+"."+grid.train.__name__
            else:
                command=[sys.executable,"-m","experiments.p012.evaluation"]
                grid.launch(Path(tmp),"generation",command,arm.device,f"GPU-{arm.device+1}")
                assert len(last)==1 and last[0]["role"]=="GPU-1" and last[0]["device"]==0
                handoff=json.loads((Path(tmp)/"TRANSPORT.json").read_bytes())
                assert handoff["original_worker_argv"]==command and handoff["physical_index"]==0
                assert handoff["transport_sha256"]==TR_SHA and handoff["transport_git_head"]==router.TRANSPORT
                assert last[0]["command"]==[sys.executable,str(router.TRANSPORT_FILE.resolve()),"--worker","0",handoff["expected_gpu_uuid"],*command]
                proof["numeric_transport_recorded"]=True
                proof["physical_index"]=handoff["physical_index"]
        if phase=="train": grid.train_arm=stop
        else: grid.evaluate=stop
        sys.argv=[str(ROUTER),phase,next(iter(router.SEEDS))]
        with contextlib.redirect_stderr(io.StringIO()):
            router.main()
        assert proof
        print(json.dumps(proof))

def main():
    router=load_router()
    checked={}
    for arm,seed in router.SEEDS.items():
        base=[PYTHON,"-m","experiments.p012.a11_grid","check",arm,"--private","/p012/private","--references","/p012/src/reports/p012_20261111","--seed",str(seed),"--d0-stats-sha",router.D0_SHA]
        original=subprocess.check_output(base)
        routed=subprocess.run([PYTHON,str(ROUTER),"check",arm],capture_output=True)
        if routed.returncode:
            raise RuntimeError(routed.stderr.decode()[-1300:])
        assert routed.stdout==original
        check=json.loads(original)
        routing=json.loads(routed.stderr.strip().splitlines()[-1])
        assert routing["arm"]==arm and routing["physical_index"]==0 and routing["registered_ordinal"]==1
        checked[arm]={"seed":seed,"approved_check_output_sha256":hashlib.sha256(original).hexdigest(),
                      "single_card_check_output_sha256":hashlib.sha256(routed.stdout).hexdigest(),
                      "training_data_sha256":check["data"]["sha256"],"rows":check["data"]["rows"]}
    probe=json.loads(subprocess.check_output([sys.executable,str(router.TRANSPORT_FILE),"--probe","0"]))
    assert probe["physical_index"]==0 and probe["cuda_uuid"]==probe["nvml_uuid"]
    phases={phase:json.loads(subprocess.check_output([sys.executable,__file__,phase])) for phase in ("train","eval")}
    cleared=[]
    for p in (Path.cwd(),router.TRANSPORT_FILE.parent,ROUTER.parent):
        head=subprocess.check_output(["git","-C",str(p),"rev-parse","HEAD"],text=True).strip()
        clean=subprocess.check_output(["git","-C",str(p),"status","--porcelain","--untracked-files=all"],text=True)==""
        assert clean
        cleared.append(dict(head=head,clean=clean))
    actual=hashlib.sha256(ROUTER.read_bytes()).hexdigest()
    gitblob=subprocess.check_output(["git","-C",str(ROUTER.parent),"show","HEAD:operations/p012/a11_single_gpu.py"])
    assert hashlib.sha256(gitblob).hexdigest()==actual
    free={n:shutil.disk_usage(path).free for n,path in (("checkpoints","/p012/training"),("evidence","/p012/runs"))}
    print(json.dumps({"checked_utc":datetime.now(timezone.utc).isoformat(),"original_and_routed_checks":checked,
        "gpu_identity":probe,"dispatch_test_with_model_work_stubbed":phases,"clean_checkouts":cleared,
        "routing_source_sha256":actual,"transport_sha256":router.TRANSPORT_SHA,"d0_stats_sha256":router.D0_SHA,
        "free_bytes":free,"scientific_training_or_generation_started":False},indent=2))

if __name__=="__main__":
    if len(sys.argv)>1: boundary(sys.argv[1])
    else: main()

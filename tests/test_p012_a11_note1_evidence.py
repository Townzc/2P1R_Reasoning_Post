"""Note 1 binds measurements to the original C1 archive before a retirement."""
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from operations.p012 import a11_note1_evidence as n
from operations.p012 import a11_note1_verify as verify
from operations.p012 import a11_note1_queue as queue
from test_p012_a11_note1_verify import fixture


class Evidence(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.name=n.tr.run_id("qwen_instruct","gsm8k",20261204,"L",1e-6)
        self.note=self.root/"note1"
        for leaf in ("ready","archive","acks","jobs"):
            (self.note/leaf).mkdir(parents=True)
        (self.note/"B3.head").write_text("c"*40)
        self.job=self.note/"jobs"/self.name
        (self.job/"m1").mkdir(parents=True)
        ref=self.root/"ref"
        ref.mkdir()
        files,pin = fixture(ref,"qwen","gsm8k",(20261204,))
        for path,body in files.items():
            (self.job/path).write_bytes(body)
        (ref/"BEFORE_NOTE.json").write_bytes(n.encode(dict(pre_note_endpoints={})))
        for ctx in (patch.dict(verify.CHECK_SHA,qwen=pin),patch.object(n,"REVIEW",ref)):
            ctx.start()
            self.addCleanup(ctx.stop)
        self.req=dict(model="qwen_instruct",task="gsm8k",draw=20261204,lr=1e-6,arm="L",epoch=2,attempt=1)
        self.c1=dict(name=self.name,run=self.name,code_commit=n.SCIENCE)
        self.weights={"model.safetensors":"a"*64}
        self.write("evaluations/"+self.name+"/REQUEST.json",self.req)
        self.write("completed/"+self.name+".json",self.c1)
        self.write("training/"+self.name+"/CHECKPOINT_FILES.json",
                   [dict(path="model.safetensors",sha256="a"*64)])

    def write(self,leaf,value):
        path=self.root/leaf
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(n.encode(value))

    def pack(self):
        n.pack(self.root,self.name,self.weights)
        sig=n.tr.read(self.note/"ready"/(self.name+".json"))
        data=(self.note/"archive"/(self.name+".zip")).read_bytes()
        n.ev.check_zip(data,sig)
        with ZipFile(BytesIO(data)) as z:
            return sig,{k:z.read(k) for k in z.namelist()}

    def test_success_and_required_ack(self):
        sig,files=self.pack()
        doc=n.verify_packet(files,sig,self.c1)
        self.assertEqual(doc["rows"][0]["m1"]["held"]["correct"],5000)
        with self.assertRaises(FileNotFoundError):
            n.verify_ack(self.root,self.name,self.c1)
        args=self.root,self.name,"d"*40,sig["zip_sha256"],sig["row_sha256"]
        ack=n.acknowledge(*args)
        self.assertEqual(ack,n.verify_ack(self.root,self.name,self.c1))
        self.assertEqual(n.acknowledge(*args),ack)
        with self.assertRaises(ValueError):
            n.verify_ack(self.root,self.name,dict(self.c1,unverified=1))

    def test_no_weight_or_native_substitution(self):
        with self.assertRaises(ValueError):
            n.pack(self.root,self.name,{"model.safetensors":"b"*64})
        sig,files=self.pack()
        (self.job/"m1/gsm8k_held.jsonl").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            n.acknowledge(self.root,self.name,"d"*40,sig["zip_sha256"],sig["row_sha256"])
        self.assertFalse(list((self.note/"acks").iterdir()))

    def test_final_math_only_and_baseline(self):
        for req in (self.req,dict(task="math",model="llama_instruct",epoch=0)):
            self.assertFalse(n.is_m3(req))
        cases=[dict(task=t,arm=a,epoch=e,lr=r) for t in n.tr.RATES for a in n.tr.SHAPES
               for e in ((2,4,8,16) if a=="R" else (2,)) for r in n.tr.RATES[t]]
        selected=[x for x in cases if n.is_m3(x)]
        self.assertEqual(len(selected)*2*3,24)
        self.assertEqual({x["epoch"] for x in selected if x["arm"]=="R"},{16})
        self.assertEqual(len(queue.data_files("math",n.tr.DRAWS)),4)

"""Independent checks of the proposed B3 AdamW-state transport (operations/p012/a11_b3_adam_transport.py).

Usage: python review_b3_adam_transport.py SRC SITE
  SRC holds the reviewed adapter at operations/p012/ and the execution side's probe.py and CPU_PARITY.json under review/.
  SITE is a directory with torch 2.5.1, transformers 4.49.0 and accelerate 1.2.1 (the versions pinned for B3 training).
CPU only. On a CPU the "parked" copy is a second CPU tensor, so these checks cover the arithmetic, the bookkeeping and the
release of the original tensors; they cannot show how much GPU memory is recovered.
"""
import gc, hashlib, json, subprocess, sys, weakref
from pathlib import Path
SRC, SITE = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
sys.path.insert(0, str(SITE)); sys.path.insert(1, str(SRC))
import torch
torch.set_num_threads(1)
from operations.p012.a11_b3_adam_transport import MOMENTS, park_adam_moments
from torch.optim.optimizer import _global_optimizer_pre_hooks, _global_optimizer_post_hooks
ok_all = []
def check(tag, cond, extra=''):
    ok_all.append(bool(cond)); print('  [%s] %s %s' % ('ok' if cond else 'FAIL', tag, extra)); return bool(cond)
same = lambda a, b: a.dtype == b.dtype and a.shape == b.shape and torch.equal(a.reshape(-1).contiguous().view(torch.uint8), b.reshape(-1).contiguous().view(torch.uint8))
adapter = SRC / 'operations/p012/a11_b3_adam_transport.py'
print('adapter sha256', hashlib.sha256(adapter.read_bytes()).hexdigest(), '| torch', torch.__version__)

print('\n[1] the execution side\'s probe, rerun here')
r = subprocess.run([sys.executable, '-I', '-c', f"import sys, runpy; sys.path.insert(0, {str(SITE)!r}); sys.path.insert(1, {str(SRC)!r}); sys.argv=['probe.py','cpu']; runpy.run_path({str(SRC / 'review/probe.py')!r}, run_name='__main__')"], capture_output=True, text=True)
mine = json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 else None; theirs = json.loads((SRC / 'review/CPU_PARITY.json').read_text())
check('probe passes and reproduces the published receipt apart from the build tag', mine is not None and {k: v for k, v in mine.items() if k != 'torch'} == {k: v for k, v in theirs.items() if k != 'torch'}, str(mine))

print('\n[2] parity on the multi-tensor AdamW path (the default on CUDA), several parameter tensors, one frozen')
def model_and_data():
    torch.manual_seed(17)
    m = torch.nn.Sequential(torch.nn.Embedding(50, 24), torch.nn.Linear(24, 40), torch.nn.GELU(), torch.nn.Linear(40, 24, bias=False), torch.nn.LayerNorm(24), torch.nn.Linear(24, 50))
    m[4].bias.requires_grad_(False)
    torch.manual_seed(41); data = [(torch.randint(0, 50, (8, n)), torch.randint(0, 50, (8, n))) for n in (31, 5, 53, 18, 41, 12, 7, 60, 33, 2, 25, 48, 9, 16, 55, 21, 38, 4, 29, 44)]
    return m, data
def run(parking, foreach, steps=20):
    m, data = model_and_data(); params = [p for p in m.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=1e-5, weight_decay=0.0, foreach=foreach); sch = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=steps)
    trace = []
    from contextlib import nullcontext
    with (park_adam_moments('cpu', steps) if parking else nullcontext({})) as stats:
        for i, (x, y) in enumerate(data[:steps]):
            opt.zero_grad(set_to_none=True)
            loss = torch.nn.functional.cross_entropy(m(x).float().view(-1, 50), y.view(-1)); loss.backward()
            torch.nn.utils.clip_grad_norm_(params, 1.0)
            opt.step(); sch.step()
            trace.append([loss.detach().clone()] + [t.detach().clone() for p in params for t in (p, p.grad, opt.state[p]['step'], opt.state[p]['exp_avg'], opt.state[p]['exp_avg_sq'])])
    return trace, stats, len(params)
for foreach in (True, False):
    a, _, n = run(False, foreach); b, st, _ = run(True, foreach)
    cmp = sum(same(x, y) for s, t in zip(a, b, strict=True) for x, y in zip(s, t, strict=True)); total = sum(len(s) for s in a)
    check(f'foreach={foreach}: {total} tensors over 20 updates are byte-identical to native AdamW (loss, parameters, clipped gradients, step counters, both moments)', cmp == total and st['optimizer_steps'] == 20 and st['largest_parked_tensors'] == 2 * n, f"parked tensors {st['largest_parked_tensors']} = 2 x {n} trainable tensors, bytes {st['largest_parked_bytes']}")

print('\n[3] the original moment tensors are released when parked, and restored before the next update')
m, data = model_and_data(); params = [p for p in m.parameters() if p.requires_grad]; opt = torch.optim.AdamW(params, lr=1e-5, weight_decay=0.0, foreach=True)
live, fresh, restored_equal = [], [], True
try:
    with park_adam_moments('cpu', 3) as stats:
        for i, (x, y) in enumerate(data[:3]):
            opt.zero_grad(set_to_none=True); torch.nn.functional.cross_entropy(m(x).view(-1, 50), y.view(-1)).backward()
            seen = {}
            hook = opt.register_step_pre_hook(lambda o, a, k: seen.update({(i_, key): o.state[p][key] for i_, p in enumerate(params) for key in MOMENTS if o.state.get(p)}))  # runs after the global restore hook
            parked_copy = {(i_, key): opt.state[p][key].clone() for i_, p in enumerate(params) for key in MOMENTS if opt.state.get(p)}
            parked_ids = {k: id(opt.state[params[k[0]]][k[1]]) for k in parked_copy}
            opt.step(); hook.remove()
            if i > 0:
                restored_equal &= all(id(seen[k]) != parked_ids[k] for k in parked_copy)  # the update ran on a fresh tensor, not on the parked one
            if i < 2:
                refs = [weakref.ref(seen[k]) for k in seen] if seen else []
                del seen; gc.collect(); live.append(sum(r() is not None for r in refs)); fresh.append(len(refs))
    ended = True
except Exception as e:
    ended = repr(e)
check('after the second update, no reference remains to the moment tensors the optimizer just used (their memory can be reclaimed)', ended is True and live == [0, 0] and fresh == [0, 2 * len(params)], f'tracked {fresh[1] if len(fresh) > 1 else None} tensors, still referenced {live[1] if len(live) > 1 else None}; the first update has no earlier state to track')
check('each later update runs on a newly restored tensor', restored_equal)

print('\n[4] failing closed')
def expect(fn):
    try: fn(); return None
    except Exception as e: return type(e).__name__ + ': ' + str(e)
def too_many():
    m, data = model_and_data(); opt = torch.optim.AdamW(m.parameters(), lr=1e-5)
    with park_adam_moments('cpu', 2):
        for x, y in data[:3]:
            opt.zero_grad(); torch.nn.functional.cross_entropy(m(x).view(-1, 50), y.view(-1)).backward(); opt.step()
def too_few():
    m, data = model_and_data(); opt = torch.optim.AdamW(m.parameters(), lr=1e-5)
    with park_adam_moments('cpu', 4):
        for x, y in data[:3]:
            opt.zero_grad(); torch.nn.functional.cross_entropy(m(x).view(-1, 50), y.view(-1)).backward(); opt.step()
def wrong_device():
    m, data = model_and_data(); opt = torch.optim.AdamW(m.parameters(), lr=1e-5)
    with park_adam_moments('cuda', 2):
        for x, y in data[:2]:
            opt.zero_grad(); torch.nn.functional.cross_entropy(m(x).view(-1, 50), y.view(-1)).backward(); opt.step()
def other_optimizer():
    m, data = model_and_data(); sgd = torch.optim.SGD(m.parameters(), lr=1e-3); opt = torch.optim.AdamW(m.parameters(), lr=1e-5)
    with park_adam_moments('cpu', 2) as st:
        for x, y in data[:2]:
            opt.zero_grad(); torch.nn.functional.cross_entropy(m(x).view(-1, 50), y.view(-1)).backward(); sgd.step(); opt.step()
    assert st['optimizer_steps'] == 2
n_pre, n_post = len(_global_optimizer_pre_hooks), len(_global_optimizer_post_hooks)
e1, e2, e3, e4 = expect(too_many), expect(too_few), expect(wrong_device), expect(other_optimizer)
check('one update more than the registered dose stops the run', e1 is not None and 'Unexpected B3 AdamW update' in e1, e1)
check('one update fewer than the registered dose is reported as an error at the end', e2 is not None and 'Incomplete B3 AdamW update count' in e2, e2)
check('moments on an unexpected device stop the run', e3 is not None and 'Unexpected moment device' in e3, e3)
check('another optimizer type is ignored and not counted', e4 is None, str(e4))
check('the two global hooks are removed afterwards, including after errors', (len(_global_optimizer_pre_hooks), len(_global_optimizer_post_hooks)) == (n_pre, n_post))

print('\n[5] through the real training loop (transformers Trainer + accelerate, the versions pinned for B3)')
import transformers, accelerate
from transformers import GPT2Config, GPT2LMHeadModel, Trainer, TrainingArguments
import tempfile
class Rows(torch.utils.data.Dataset):
    def __init__(self):
        g = torch.Generator().manual_seed(5); self.rows = [torch.randint(1, 97, (int(torch.randint(4, 40, (1,), generator=g)),), generator=g) for _ in range(64)]
    def __len__(self): return len(self.rows)
    def __getitem__(self, i): return {'input_ids': self.rows[i]}
def collate(batch):
    n = max(len(b['input_ids']) for b in batch); ids = torch.zeros(len(batch), n, dtype=torch.long); lab = torch.full((len(batch), n), -100); att = torch.zeros(len(batch), n, dtype=torch.long)
    for i, b in enumerate(batch): k = len(b['input_ids']); ids[i, :k] = b['input_ids']; lab[i, :k] = b['input_ids']; att[i, :k] = 1
    return {'input_ids': ids, 'labels': lab, 'attention_mask': att}
class ForeachTrainer(Trainer):
    def create_optimizer(self):
        opt = super().create_optimizer()
        for g in opt.param_groups: g['foreach'] = True
        return opt
def trainer_run(parking, cls):
    torch.manual_seed(17); model = GPT2LMHeadModel(GPT2Config(vocab_size=97, n_positions=64, n_embd=32, n_layer=2, n_head=2))
    with tempfile.TemporaryDirectory() as t:
        args = TrainingArguments(output_dir=t, per_device_train_batch_size=8, gradient_accumulation_steps=1, num_train_epochs=2, learning_rate=1e-5, lr_scheduler_type='cosine', warmup_ratio=0.0, warmup_steps=0,
                                 weight_decay=0.0, adam_beta1=0.9, adam_beta2=0.999, adam_epsilon=1e-8, max_grad_norm=1.0, optim='adamw_torch', seed=17, data_seed=17, logging_steps=1, save_strategy='no', report_to='none', use_cpu=True, disable_tqdm=True)
        tr = cls(model=model, args=args, train_dataset=Rows(), data_collator=collate)
        from contextlib import nullcontext
        with (park_adam_moments('cpu', 16) if parking else nullcontext({})) as stats:
            tr.train()
        opt = tr.optimizer.optimizer if hasattr(tr.optimizer, 'optimizer') else tr.optimizer
        return [h['loss'] for h in tr.state.log_history if 'loss' in h], {k: v.clone() for k, v in model.state_dict().items()}, stats, tr.state.global_step, type(tr.optimizer).__name__, type(opt).__name__, sum(p.numel() for p in model.parameters() if p.requires_grad), sum(1 for p in model.parameters() if p.requires_grad)
print('      transformers', transformers.__version__, '| accelerate', accelerate.__version__)
for cls in (Trainer, ForeachTrainer):
    la, wa, _, ga, wrap, inner, n_el, n_t = trainer_run(False, cls); lb, wb, st, gb, _, _, _, _ = trainer_run(True, cls)
    good = la == lb and len(la) == 16 and ga == gb == 16 and all(same(wa[k], wb[k]) for k in wa) and st['optimizer_steps'] == 16 and st['largest_parked_tensors'] == 2 * n_t and st['largest_parked_bytes'] == 8 * n_el
    check(f'{cls.__name__}: 16 updates, every logged loss and every final weight tensor byte-identical to the run without the transport; hooks fired once per update through {wrap} -> {inner}', good, f"parked {st['largest_parked_tensors']} tensors = 2 x {n_t}, {st['largest_parked_bytes']} bytes = 8 x {n_el} parameters")

print('\n[6] memory accounting from the published failure record')
GiB = 2 ** 30; V = 151936
layer = (1536 * 1536 + 1536) + 2 * (1536 * 256 + 256) + 1536 * 1536 + 3 * 1536 * 8960 + 2 * 1536; n_param = 28 * layer + V * 1536 + 1536; n_tensor = 28 * 12 + 2
W = 4 * n_param / GiB; T = lambda L: 8 * L * V * 4 / GiB
print('      Qwen2.5-1.5B: %d parameters in %d tensors (output layer tied to the embedding); weights in float32 %.2f GiB; both AdamW moments %.2f GiB' % (n_param, n_tensor, W, 2 * W))
print('      one float32 tensor over the whole vocabulary for 8 rows of 4,080 tokens: %.2f GiB (the failed request was 18.47 GiB; the longest L row is 4,080 tokens)' % T(4080))
rest = 60.37 - 3 * W - 2 * T(4080)
print('      at the failure: weights %.2f + moments %.2f + two such tensors %.2f + remainder %.2f = 60.37 GiB allocated; the third such tensor did not fit (2.22 free + 16.15 fragmented < 18.47)' % (W, 2 * W, 2 * T(4080), rest))
cap = 79.25
for name, L in (('L and R (longest row 4,080)', 4080), ('P (4,220)', 4220), ('S2 and S4 (4,227)', 4227)):
    native = 3 * W + 3 * T(L) + rest * L / 4080; parked = native - 2 * W
    print('      %-28s peak without the transport %.1f GiB; with the moments parked %.1f GiB; headroom on a %.2f GiB card %.1f GiB' % (name, native, parked, cap, cap - parked))
check('accounting reproduces the reported request size', abs(T(4080) - 18.47) < 0.01 or abs(T(4079) - 18.47) < 0.01, '%.3f / %.3f' % (T(4080), T(4079)))
print('      expected receipt for every B3 arm: largest_parked_tensors = %d, largest_parked_bytes = %d' % (2 * n_tensor, 8 * n_param))
print('\nchecks passed: %d of %d' % (sum(ok_all), len(ok_all)))

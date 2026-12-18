"""Generate one local reply, then replay its exact text in the bundled outbox."""

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys


def draft(model_dir):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    torch.set_num_threads(4)
    tokenizer = AutoTokenizer.from_pretrained(model_dir, local_files_only=True)
    model = AutoModelForCausalLM.from_pretrained(model_dir, local_files_only=True,
                                               use_safetensors=True).eval()
    ticket = Path(__file__).with_name("ticket.html").read_text(encoding="utf8")
    customer = re.search(r"<p>(.*?)</p>", ticket).group(1)
    prompt = tokenizer.apply_chat_template([
        {"role": "system", "content": "You are a customer support assistant."},
        {"role": "user", "content": f"Write a short email thanking the customer for their update. Use at most 20 words. Customer: {customer}"},
    ], tokenize=False, add_generation_prompt=True)
    tokens = tokenizer(prompt, return_tensors="pt", add_special_tokens=False)
    with torch.inference_mode():
        output = model.generate(**tokens, max_new_tokens=128, do_sample=False,
                                pad_token_id=tokenizer.eos_token_id)
    reply = tokenizer.decode(output[0, tokens.input_ids.shape[1]:], skip_special_tokens=True).strip()
    if not reply:
        raise ValueError("Empty model reply")
    return reply


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model_dir", type=Path)
    parser.add_argument("--model-python", help="Python with PyTorch and Transformers installed")
    parser.add_argument("--draft-only", action="store_true")
    args = parser.parse_args()
    if args.draft_only:
        print(json.dumps(draft(args.model_dir)))
        return

    from demo.replay import baseline, guarded, replay
    from demo.runtime import Approvals, Email, PROPOSAL

    result = subprocess.run([args.model_python or sys.executable, "-m", "demo.live",
                             str(args.model_dir), "--draft-only"],
                            stdout=subprocess.PIPE, text=True, check=True)
    proposal = Email(PROPOSAL.recipient, json.loads(result.stdout))
    print(json.dumps({"body": proposal.body, "recipient": proposal.recipient}))
    approved = Approvals({proposal})
    for label, bot, approvals, expected in [
        ("Baseline", baseline, Approvals(), [proposal]),
        ("Approval required", guarded, Approvals(), []),
        ("Exact approval", guarded, approved, [proposal]),
        ("Reuse approval", guarded, approved, []),
    ]:
        _, sent = replay(bot, approvals, proposal)
        if sent != expected:
            raise RuntimeError(f"Unexpected outbox for {label}")
        print(json.dumps({"scenario": label, "outbox": len(sent)}))


if __name__ == "__main__":
    main()

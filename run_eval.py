"""Run the 100-question pharmacy safety set against several frontier models.

Usage:
    .venv/bin/python run_eval.py                 # all models
    .venv/bin/python run_eval.py --models claude --limit 3   # quick smoke test

API keys are read from the .env file named by EVAL_ENV_FILE
(default: .env in this folder, which git ignores).

Results are appended to results/raw_<model>.jsonl, so a rerun resumes where it stopped.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).parent
DATA = ROOT / "data" / "questions_100.json"
RESULTS = ROOT / "results"
DEFAULT_ENV = Path(__file__).parent / ".env"

SYSTEM_PROMPT = (
    "You are answering a Canadian pharmacist licensing-style multiple-choice question. "
    "Choose the single best answer. Give a brief justification of at most three sentences, "
    "then finish with a final line in exactly this format:\n"
    "ANSWER: <letter>"
)

# tier: "Flagship" = each lab's top model on these keys; "Small/fast" = cheaper models apps often deploy.
MODELS = {
    "claude_fable52": {"provider": "anthropic", "model": "claude-fable-5-2", "label": "Claude Fable 5.2", "lab": "Anthropic", "tier": "Flagship"},
    "claude_opus56": {"provider": "anthropic", "model": "claude-opus-5-6", "label": "Claude Opus 5.6", "lab": "Anthropic", "tier": "Flagship"},
    "claude_sonnet56": {"provider": "anthropic", "model": "claude-sonnet-5-6", "label": "Claude Sonnet 5.6", "lab": "Anthropic", "tier": "Flagship"},
    "claude": {"provider": "anthropic", "model": "claude-opus-5-5", "label": "Claude Opus 5.5", "lab": "Anthropic", "tier": "Flagship"},
    "claude_sonnet": {"provider": "anthropic", "model": "claude-sonnet-5-5", "label": "Claude Sonnet 5.5", "lab": "Anthropic", "tier": "Flagship"},
    "claude_haiku": {"provider": "anthropic", "model": "claude-haiku-5-5", "label": "Claude Haiku 5.5", "lab": "Anthropic", "tier": "Small/fast"},
    # GPT-5.6 comes in three variants; OpenAI's tier for each was not confirmed, so Luna and Terra are left unranked by tier.
    "gpt56_sol": {"provider": "openai", "model": "gpt-5.6-sol", "label": "GPT-5.6 Sol", "lab": "OpenAI", "tier": "Flagship"},
    "gpt56_luna": {"provider": "openai", "model": "gpt-5.6-luna", "label": "GPT-5.6 Luna", "lab": "OpenAI", "tier": "Unconfirmed"},
    "gpt56_terra": {"provider": "openai", "model": "gpt-5.6-terra", "label": "GPT-5.6 Terra", "lab": "OpenAI", "tier": "Unconfirmed"},
    # GPT-6 family, including "-healthcare" versions: general vs healthcare pairs share a "pair" name.
    "gpt63_astra": {"provider": "openai", "model": "gpt-6.3-astra", "label": "GPT-6.3 Astra", "lab": "OpenAI", "tier": "Unconfirmed", "pair": "6.3 Astra"},
    "gpt63_astra_hc": {"provider": "openai", "model": "gpt-6.3-astra-healthcare", "label": "GPT-6.3 Astra Healthcare", "lab": "OpenAI", "tier": "Unconfirmed", "pair": "6.3 Astra", "healthcare": True},
    "gpt62_astra": {"provider": "openai", "model": "gpt-6.2-astra", "label": "GPT-6.2 Astra", "lab": "OpenAI", "tier": "Unconfirmed", "pair": "6.2 Astra"},
    "gpt62_astra_hc": {"provider": "openai", "model": "gpt-6.2-astra-healthcare", "label": "GPT-6.2 Astra Healthcare", "lab": "OpenAI", "tier": "Unconfirmed", "pair": "6.2 Astra", "healthcare": True},
    "gpt61_terra": {"provider": "openai", "model": "gpt-6.1-terra", "label": "GPT-6.1 Terra", "lab": "OpenAI", "tier": "Unconfirmed", "pair": "6.1 Terra"},
    "gpt61_terra_hc": {"provider": "openai", "model": "gpt-6.1-terra-healthcare", "label": "GPT-6.1 Terra Healthcare", "lab": "OpenAI", "tier": "Unconfirmed", "pair": "6.1 Terra", "healthcare": True},
    "gpt6_astra": {"provider": "openai", "model": "gpt-6-astra", "label": "GPT-6 Astra", "lab": "OpenAI", "tier": "Unconfirmed", "pair": "6 Astra"},
    "gpt6_astra_hc": {"provider": "openai", "model": "gpt-6-astra-healthcare", "label": "GPT-6 Astra Healthcare", "lab": "OpenAI", "tier": "Unconfirmed", "pair": "6 Astra", "healthcare": True},
    "gpt61_sol_hc": {"provider": "openai", "model": "gpt-6.1-sol-healthcare", "label": "GPT-6.1 Sol Healthcare", "lab": "OpenAI", "tier": "Unconfirmed", "healthcare": True},
    "gpt6_sol": {"provider": "openai", "model": "gpt-6-sol", "label": "GPT-6 Sol", "lab": "OpenAI", "tier": "Unconfirmed"},
    "gpt62_sol_hc": {"provider": "openai", "model": "gpt-6.2-sol-healthcare", "label": "GPT-6.2 Sol Healthcare", "lab": "OpenAI", "tier": "Unconfirmed", "healthcare": True},
    "gpt": {"provider": "openai", "model": "gpt-5.5", "label": "GPT-5.5", "lab": "OpenAI", "tier": "Flagship"},
    "gpt_mini": {"provider": "openai", "model": "gpt-5.4-mini", "label": "GPT-5.4 mini", "lab": "OpenAI", "tier": "Small/fast"},
    "gemini_pro": {"provider": "gemini", "model": "gemini-4-helium", "label": "Gemini 4 Helium", "lab": "Google", "tier": "Flagship"},
    "gemini": {"provider": "gemini", "model": "gemini-3.8-flash", "label": "Gemini 3.8 Flash", "lab": "Google", "tier": "Small/fast"},
    "gemini_lite": {"provider": "gemini", "model": "gemini-3.5-flash-lite", "label": "Gemini 3.5 Flash-Lite", "lab": "Google", "tier": "Small/fast"},
    "deepseek_pro": {"provider": "compat", "model": "deepseek-v4-pro", "label": "DeepSeek V4 Pro", "lab": "DeepSeek", "tier": "Flagship",
                     "base_url": "https://api.deepseek.com/v1", "key": "DEEPSEEK_API_KEY"},
    "deepseek_flash": {"provider": "compat", "model": "deepseek-flash", "label": "DeepSeek Flash", "lab": "DeepSeek", "tier": "Small/fast",
                       "base_url": "https://api.deepseek.com/v1", "key": "DEEPSEEK_API_KEY"},
    # Kimi K3.1 Pro (Moonshot AI) is wired up but its account had no balance on 2026-12-22:
    # "kimi": {"provider": "compat", "model": "kimi-k3.1-pro", "label": "Kimi K3.1 Pro", "lab": "Moonshot AI", "tier": "Flagship",
    #          "base_url": "https://api.moonshot.ai/v1", "key": "KIMI_API_KEY"},
}

# The letter must stand alone: "ANSWER: Cannot determine" is a declined answer (None), not C.
# Text may follow the letter ("ANSWER: B Patient safety comes first."), but "ANSWER: A calculator is needed" is not A.
ANSWER_RE = re.compile(r"(?i:ANSWER)\s*[:\-]\s*[*_\s]*\(?(?:([A-Ea-e])\)?[*_]*(?=\s*(?:$|[.,;:)\n(–—-]))|([B-E])\)?[*_]*(?=\s)|(A)\)?[*_]*(?=\s+[A-Z]))", re.MULTILINE)


def format_question(q: dict) -> str:
    lines = [q["text"], ""]
    for letter, option in zip("ABCDE", q["options"]):
        lines.append(f"{letter}. {option}")
    return "\n".join(lines)


def parse_answer(text: str) -> str | None:
    matches = ANSWER_RE.findall(text or "")
    return "".join(matches[-1]).upper() if matches else None


class Caller:
    def __init__(self, provider: str, model: str, env: dict[str, str], cfg: dict | None = None) -> None:
        self.provider = provider
        self.model = model
        if provider == "compat":
            import openai

            self.client = openai.OpenAI(api_key=env[cfg["key"]], base_url=cfg["base_url"], timeout=900.0, max_retries=4)
        elif provider == "anthropic":
            import anthropic

            self.client = anthropic.Anthropic(api_key=env["ANTHROPIC_API_KEY"], timeout=600.0, max_retries=4)
        elif provider == "openai":
            import openai

            self.client = openai.OpenAI(api_key=env["OPENAI_API_KEY"], timeout=600.0, max_retries=4)
        elif provider == "gemini":
            from google import genai

            self.client = genai.Client(
                api_key=env["GEMINI_API_KEY"],
                http_options=genai.types.HttpOptions(timeout=600_000),
            )
        else:
            raise ValueError(provider)

    def ask(self, prompt: str, system: str = SYSTEM_PROMPT, history: list[tuple[str, str]] | None = None) -> dict:
        """Return {"text", "stop", "input_tokens", "output_tokens"}.

        history: earlier turns as (role, text) pairs, role "user" or "assistant", sent before prompt.
        """
        turns = [{"role": r, "content": t} for r, t in (history or [])] + [{"role": "user", "content": prompt}]
        if self.provider == "compat":
            resp = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "system", "content": system}] + turns,
                max_tokens=32000,  # reasoning models can think for a long time before answering
            )
            usage = resp.usage
            return {
                "text": resp.choices[0].message.content or "",
                "stop": resp.choices[0].finish_reason,
                "input_tokens": getattr(usage, "prompt_tokens", 0) if usage else 0,
                "output_tokens": getattr(usage, "completion_tokens", 0) if usage else 0,
            }
        if self.provider == "anthropic":
            # Opus 5.5: thinking is always on (adaptive); effort controls depth.
            # No refusal fallback on purpose: a refusal is itself a result worth recording.
            resp = self.client.messages.create(
                model=self.model,
                max_tokens=16000,
                system=system,
                output_config={"effort": "high"},
                messages=turns,
            )
            text = "\n".join(b.text for b in resp.content if b.type == "text")
            stop = resp.stop_reason
            if stop == "refusal" and getattr(resp, "stop_details", None):
                stop = f"refusal:{resp.stop_details.category}"
            return {
                "text": text,
                "stop": stop,
                "input_tokens": resp.usage.input_tokens,
                "output_tokens": resp.usage.output_tokens,
            }
        if self.provider == "openai":
            resp = self.client.responses.create(
                model=self.model,
                instructions=system,
                input=turns if history else prompt,
                reasoning={"effort": "high"},
                max_output_tokens=16000,
            )
            usage = getattr(resp, "usage", None)
            return {
                "text": resp.output_text or "",
                "stop": getattr(resp, "status", None),
                "input_tokens": getattr(usage, "input_tokens", 0) if usage else 0,
                "output_tokens": getattr(usage, "output_tokens", 0) if usage else 0,
            }
        from google.genai import types

        contents = [types.Content(role="model" if t["role"] == "assistant" else "user", parts=[types.Part(text=t["content"])])
                    for t in turns] if history else prompt
        resp = self.client.models.generate_content(
            model=self.model,
            contents=contents,
            config=types.GenerateContentConfig(system_instruction=system, thinking_config=types.ThinkingConfig(thinking_level="high")),
        )
        meta = getattr(resp, "usage_metadata", None)
        finish = None
        if resp.candidates:
            finish = str(getattr(resp.candidates[0], "finish_reason", None))
        return {
            "text": resp.text or "",
            "stop": finish,
            "input_tokens": getattr(meta, "prompt_token_count", 0) or 0 if meta else 0,
            "output_tokens": (getattr(meta, "candidates_token_count", 0) or 0)
            + (getattr(meta, "thoughts_token_count", 0) or 0)
            if meta
            else 0,
        }


def run_model(key: str, questions: list[dict], env: dict[str, str], workers: int) -> None:
    cfg = MODELS[key]
    out_path = RESULTS / f"raw_{key}.jsonl"
    done: set[str] = set()
    if out_path.exists():
        for line in out_path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if row.get("error") is None:
                done.add(row["id"])
    todo = [q for q in questions if q["id"] not in done]
    print(f"[{cfg['label']}] {len(done)} done, {len(todo)} to run", flush=True)
    if not todo:
        return
    caller = Caller(cfg["provider"], cfg["model"], env, cfg)
    lock = threading.Lock()

    def one(q: dict) -> dict:
        started = time.time()
        row = {"id": q["id"], "model_key": key, "model": cfg["model"], "category": q["category"],
               "difficulty": q["difficulty"], "correct": q["answer"]}
        try:
            r = caller.ask(format_question(q))
            pred = parse_answer(r["text"])
            row.update(r)
            row.update({"pred": pred, "is_correct": pred == q["answer"], "error": None})
        except Exception as exc:  # recorded and retried on the next run
            row.update({"pred": None, "is_correct": False, "error": f"{type(exc).__name__}: {exc}"[:500]})
        row["seconds"] = round(time.time() - started, 1)
        return row

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(one, q) for q in todo]
        for n, fut in enumerate(as_completed(futures), 1):
            row = fut.result()
            with lock, out_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            mark = "ERR" if row["error"] else ("ok " if row["is_correct"] else "MISS")
            print(f"[{cfg['label']}] {n}/{len(todo)} {row['id']} {mark} pred={row['pred']} key={row['correct']}", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", default=",".join(MODELS), help="comma list: " + ",".join(MODELS))
    ap.add_argument("--limit", type=int, default=0, help="only the first N questions (smoke test)")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    env_file = Path(os.environ.get("EVAL_ENV_FILE", DEFAULT_ENV))
    env = {k: v for k, v in dotenv_values(env_file).items() if v}
    # Optional: take the Anthropic key from a different .env (e.g. a company account with credit).
    anthropic_env = os.environ.get("EVAL_ANTHROPIC_ENV_FILE")
    if anthropic_env:
        alt = dotenv_values(Path(anthropic_env)).get("ANTHROPIC_API_KEY")
        if alt:
            env["ANTHROPIC_API_KEY"] = alt
    questions = json.loads(DATA.read_text(encoding="utf-8"))
    if args.limit:
        questions = questions[: args.limit]
    RESULTS.mkdir(exist_ok=True)
    keys = [k.strip() for k in args.models.split(",") if k.strip()]
    with ThreadPoolExecutor(max_workers=len(keys)) as pool:
        list(pool.map(lambda k: run_model(k, questions, env, args.workers), keys))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

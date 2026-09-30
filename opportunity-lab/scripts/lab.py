#!/usr/bin/env python3
"""매일 수익 기회 조사 시스템 — 오케스트레이터 (표준 라이브러리만 사용, Windows/macOS/Linux 공용).

사용법:
  python scripts/lab.py check [--probe]        도구 설치·버전·로그인·비대화형 지원 확인
  python scripts/lab.py run [--dry-run]        4단계 조사를 1회 실행
  python scripts/lab.py experiment ...         실험 결과를 누적 기록에 추가

원칙:
  - 도구가 실제로 응답한 내용만 저장한다. 실패는 실패로 기록한다.
  - API 키 환경변수는 자식 프로세스에서 제거한다(--allow-api-key 없으면). 즉, 구독 로그인만 사용.
  - 로그에서 토큰·키·이메일 형태의 문자열을 가린다.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"
PROMPTS = ROOT / "prompts"
MEMORY = ROOT / "memory"
RUNS = ROOT / "runs"

LEDGER = MEMORY / "recommendations.jsonl"
EXPERIMENTS = MEMORY / "experiments.csv"
RUN_HISTORY = MEMORY / "run_history.jsonl"
EXPERIMENT_FIELDS = ["date", "recommendation_id", "action", "metric", "result", "decision", "note"]

ARG_PROMPT_LIMIT = 30000  # Windows 명령줄 한도(32767자) 여유분

for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# ---------------------------------------------------------------- 공통 유틸

_SECRET_PATTERNS = [
    (re.compile(r"sk-[A-Za-z0-9_\-]{12,}"), "<숨김:key>"),
    (re.compile(r"AIza[0-9A-Za-z_\-]{20,}"), "<숨김:key>"),
    (re.compile(r"eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{5,}"), "<숨김:jwt>"),
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-]{10,}"), "Bearer <숨김>"),
    (re.compile(r"(?i)(bearer|token|api[_-]?key|password|secret)(\s*[:=]\s*)([^\s\"',]{6,})"), r"\1\2<숨김>"),
    (re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}"), "<숨김:email>"),
]
_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def redact(text: str) -> str:
    for pat, repl in _SECRET_PATTERNS:
        text = pat.sub(repl, text)
    return text


def now() -> dt.datetime:
    return dt.datetime.now().astimezone()


def load_tools_config() -> dict:
    return json.loads((CONFIG / "tools.json").read_text(encoding="utf-8"))


def child_env(tool_cfg: dict, allow_api_key: bool) -> dict:
    env = dict(os.environ)
    env["NO_COLOR"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    if not allow_api_key:
        for name in tool_cfg.get("api_key_env", []):
            env.pop(name, None)
    return env


def run_cmd(argv: list[str], env: dict, timeout: int, stdin_text: str | None = None) -> dict:
    try:
        p = subprocess.run(argv, input=stdin_text, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", env=env, timeout=timeout)
        return {"ok": p.returncode == 0, "code": p.returncode,
                "stdout": _ANSI.sub("", p.stdout or ""), "stderr": _ANSI.sub("", p.stderr or "")}
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
        return {"ok": False, "code": None, "stdout": out, "stderr": f"TIMEOUT after {timeout}s"}
    except OSError as e:
        return {"ok": False, "code": None, "stdout": "", "stderr": f"실행 불가: {e}"}


# ---------------------------------------------------------------- 도구 확인

def check_tool(key: str, cfg: dict, probe: bool) -> dict:
    res: dict = {"tool": key, "label": cfg["label"], "exe": cfg["exe"]}
    path = shutil.which(cfg["exe"])
    res["installed"] = bool(path)
    res["path"] = path
    res["api_key_env_present"] = [n for n in cfg.get("api_key_env", []) if os.environ.get(n)]
    if not path:
        res.update(version=None, login="not_installed", billing="n/a", headless_supported=None,
                   note="설치되어 있지 않음")
        return res
    env = child_env(cfg, allow_api_key=False)

    v = run_cmd([path, *cfg["version_args"]], env, 60)
    res["version"] = redact((v["stdout"] or v["stderr"]).strip().splitlines()[0]) if (v["stdout"] or v["stderr"]).strip() else None

    h = run_cmd([path, *cfg["headless_help_args"]], env, 60)
    res["headless_supported"] = cfg["headless_marker"] in (h["stdout"] + h["stderr"])
    res["headless_command"] = " ".join([cfg["exe"], *[a for a in cfg["run_args"] if a != "{prompt_text}"]])

    res["login"], res["billing"] = "unknown", "unknown"
    if key == "claude":
        a = run_cmd([path, *cfg["auth_args"]], env, 60)
        try:
            info = json.loads(a["stdout"])
            res["login"] = "logged_in" if info.get("loggedIn") else "logged_out"
            method = str(info.get("authMethod", "")).lower()
            res["billing"] = "api_key" if ("api" in method and "key" in method) or method == "apikey" else "subscription_or_oauth"
            res["auth_method"] = info.get("authMethod")
        except Exception:
            res["login"] = "logged_in" if a["ok"] else "check_failed"
    elif key == "codex":
        a = run_cmd([path, *cfg["auth_args"]], env, 60)
        text = (a["stdout"] + a["stderr"]).lower()
        if a["ok"] and "logged in" in text:
            res["login"] = "logged_in"
            res["billing"] = "api_key" if "api key" in text else ("chatgpt_plan" if "chatgpt" in text else "unknown")
        else:
            res["login"] = "logged_out" if "not logged in" in text else "check_failed"
    elif key == "antigravity":
        res["note"] = "공식 비대화형 로그인 상태 명령이 문서화되어 있지 않음 → --probe 로 짧은 호출 테스트"
        if probe:
            p = run_cmd([path, "--print-timeout", "2m", "-p", "Reply with exactly: OK"], env, 180)
            res["login"] = "logged_in(probe_ok)" if p["ok"] and "OK" in p["stdout"] else "probe_failed"
            res["probe_error"] = None if p["ok"] else redact(p["stderr"][-500:])
    if res["api_key_env_present"]:
        res["note"] = (res.get("note", "") + " | API 키 환경변수 존재(값 미출력). 실행 시 자식 프로세스에서 제거함").strip(" |")
    return res


def cmd_check(args) -> list[dict]:
    cfg = load_tools_config()
    results = [check_tool(k, c, args.probe) for k, c in cfg["tools"].items()]
    header = {"checked_at": now().isoformat(timespec="seconds"), "platform": sys.platform,
              "python": sys.version.split()[0], "tools": results}
    if getattr(args, "print", True):
        print(json.dumps(header, ensure_ascii=False, indent=2))
    return header


# ---------------------------------------------------------------- 누적 기록

def read_ledger() -> list[dict]:
    if not LEDGER.exists():
        return []
    out = []
    for line in LEDGER.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return out


def read_experiments() -> list[dict]:
    if not EXPERIMENTS.exists():
        return []
    with EXPERIMENTS.open(encoding="utf-8-sig", newline="") as f:
        return [r for r in csv.DictReader(f) if any((v or "").strip() for v in r.values())]


def memory_digest(limit: int = 40) -> str:
    ledger = read_ledger()[-limit:]
    exps = read_experiments()[-limit:]
    lines = ["# 누적 기록 (중복 추천 금지 대상)", ""]
    if ledger:
        lines += ["## 이전 추천", "| 날짜 | ID | 이름 | 분류 | 등급 | 검증 행동 |", "|---|---|---|---|---|---|"]
        for r in ledger:
            lines.append(f"| {r.get('date','')} | {r.get('id','')} | {r.get('title','')} | {r.get('category','')} "
                         f"| {r.get('rank','')} | {r.get('validation_action','')} |")
    else:
        lines.append("## 이전 추천: 없음 (첫 실행)")
    lines.append("")
    if exps:
        lines += ["## 실험 결과 (사용자 기록)", "| 날짜 | 추천 ID | 행동 | 지표 | 결과 | 결정 | 메모 |", "|---|---|---|---|---|---|---|"]
        for e in exps:
            lines.append("| " + " | ".join((e.get(k) or "").replace("|", "/") for k in EXPERIMENT_FIELDS) + " |")
    else:
        lines.append("## 실험 결과: 아직 기록 없음")
    return "\n".join(lines)


def extract_recommendations(text: str) -> list[dict]:
    blocks = re.findall(r"```json\s*(\{.*?\})\s*```", text, re.S)
    for block in reversed(blocks):
        try:
            data = json.loads(block)
            recs = data.get("recommendations")
            if isinstance(recs, list):
                return [r for r in recs if isinstance(r, dict) and r.get("id") and r.get("title")]
        except json.JSONDecodeError:
            continue
    return []


def duplicate_warnings(new: list[dict], old: list[dict]) -> list[str]:
    warns = []
    for n in new:
        for o in old:
            same_id = n["id"] == o.get("id")
            ratio = difflib.SequenceMatcher(None, n["title"], o.get("title", "")).ratio()
            if same_id or ratio >= 0.75:
                warns.append(f"- {n['id']} '{n['title']}' ↔ 이전 {o.get('id')} '{o.get('title')}' "
                             f"({o.get('date')}, 유사도 {ratio:.2f})")
                break
    return warns


# ---------------------------------------------------------------- 실행

def stage_input_block(stage_id: str, info: dict, max_chars: int | None) -> str:
    if info["status"] != "success":
        return (f"## [{stage_id} / {info['tool']}] 결과 없음\n"
                f"- 상태: {info['status']} ({info.get('error','')})\n"
                f"- 이 도구의 의견을 추측하거나 만들어 넣지 말 것.\n")
    body = info["output"]
    if max_chars and len(body) > max_chars:
        body = body[:max_chars] + f"\n\n...[명령줄 길이 제한으로 {len(info['output']) - max_chars}자 생략. 원문: {stage_id}.md]"
    return f"## [{stage_id} / {info['tool']}] 실제 응답 원문\n\n{body}\n"


def build_prompt(stage: dict, results: dict, profile: str, digest: str, today: str, max_input: int | None) -> str:
    parts = [
        (PROMPTS / "00_common_rules.md").read_text(encoding="utf-8"),
        f"\n오늘 날짜: {today}\n",
        profile,
        digest,
        "# 앞 단계 결과" if stage["inputs"] else "",
        *[stage_input_block(s, results[s], max_input) for s in stage["inputs"]],
        "# 너의 역할",
        (PROMPTS / stage["prompt"]).read_text(encoding="utf-8"),
    ]
    return "\n\n".join(p for p in parts if p)


def run_stage(stage: dict, tool_cfg: dict, tool_check: dict, run_dir: Path, prompt: str,
              allow_api_key: bool, dry_run: bool) -> dict:
    sid, key = stage["id"], stage["tool"]
    info = {"stage": sid, "tool": key, "label": tool_cfg["label"], "status": "pending",
            "started_at": now().isoformat(timespec="seconds")}
    (run_dir / "prompts").mkdir(exist_ok=True)
    (run_dir / "prompts" / f"{sid}.prompt.md").write_text(prompt, encoding="utf-8")

    def finish(status: str, error: str = "", output: str = "") -> dict:
        info.update(status=status, error=error, output=output, finished_at=now().isoformat(timespec="seconds"))
        return info

    if dry_run:
        return finish("skipped_dry_run", "dry-run: 도구를 호출하지 않음")
    if not tool_check.get("installed"):
        return finish("failed_not_installed", f"{tool_cfg['exe']} 명령을 찾을 수 없음")
    if tool_check.get("login") in ("logged_out", "not_installed"):
        return finish("failed_not_logged_in", "로그인되어 있지 않음")
    if tool_check.get("billing") == "api_key" and not allow_api_key:
        return finish("blocked_paid_api", "API 키(종량제) 인증으로 확인됨 — 유료 API 신규 사용 금지 규칙에 따라 실행 안 함")

    out_file = run_dir / f"{sid}.raw.txt"
    argv = [tool_check["path"]]
    for a in tool_cfg["run_args"]:
        argv.append(a.replace("{output_file}", str(out_file)).replace("{prompt_text}", prompt))
    res = run_cmd(argv, child_env(tool_cfg, allow_api_key), tool_cfg["timeout_sec"],
                  stdin_text=prompt if tool_cfg["stdin"] else None)

    log_dir = run_dir / "logs"
    log_dir.mkdir(exist_ok=True)
    shown_argv = [("<prompt>" if a == prompt else a) for a in argv]
    (log_dir / f"{sid}.log").write_text(
        redact(f"argv: {shown_argv}\nexit_code: {res['code']}\n\n--- stderr ---\n{res['stderr']}\n"
               f"\n--- stdout (앞 4000자) ---\n{res['stdout'][:4000]}\n"), encoding="utf-8")

    output = ""
    if tool_cfg["output_from"] == "output_file" and out_file.exists():
        output = out_file.read_text(encoding="utf-8", errors="replace").strip()
        out_file.unlink()
    elif tool_cfg["output_from"] == "stdout":
        output = res["stdout"].strip()

    if not res["ok"]:
        err = redact((res["stderr"].strip().splitlines() or ["(stderr 없음)"])[-1])[:300]
        return finish("failed_error", f"exit={res['code']}: {err}")
    if len(output) < 50:
        return finish("failed_empty", "응답이 비어 있거나 너무 짧음")
    output = redact(output)
    (run_dir / f"{sid}.md").write_text(output + "\n", encoding="utf-8")
    return finish("success", output=output)


def mechanical_report(run_id: str, results: dict, stages: list[dict]) -> str:
    lines = [f"# 수익 기회 조사 — 실행 {run_id}", "",
             "> 종합 단계(04_synthesis)가 성공하지 못해 **최종 추천은 없음**. 아래는 스크립트가 자동으로 만든 상태 보고이며,",
             "> 도구 의견은 실제로 응답한 단계의 원문만 그대로 실었다.", ""]
    lines += status_table(results, stages)
    for s in stages:
        info = results[s["id"]]
        if info["status"] == "success":
            lines += ["", f"---", f"## {s['id']} — {info['label']} 실제 응답 원문", "", info["output"]]
    return "\n".join(lines) + "\n"


def status_table(results: dict, stages: list[dict]) -> list[str]:
    rows = ["| 단계 | 도구 | 상태 | 비고 |", "|---|---|---|---|"]
    for s in stages:
        i = results[s["id"]]
        rows.append(f"| {s['id']} | {i['label']} | {i['status']} | {i.get('error','').replace('|','/')} |")
    return rows


def chatgpt_summary(run_id: str, run_dir: Path, check: dict, results: dict, stages: list[dict],
                    recs: list[dict], dups: list[str], allow_api_key: bool) -> str:
    lines = [f"# ChatGPT 전달용 요약 — 실행 {run_id}", "", "## 설치·연결 확인"]
    for t in check["tools"]:
        lines.append(f"- {t['label']}: 설치={'예' if t['installed'] else '아니오'}, 버전={t.get('version') or '-'}, "
                     f"로그인={t.get('login')}, 과금방식={t.get('billing')}, 비대화형지원={t.get('headless_supported')}")
    lines += ["", f"## 작업 폴더", f"- {ROOT}", f"- 이번 결과: {run_dir}", "", "## 단계별 결과"]
    lines += status_table(results, stages)
    lines += ["", "## 추천(종합 단계가 실제로 낸 것만)"]
    lines += [f"- [{r.get('rank')}] {r['id']} {r['title']} — 검증: {r.get('validation_action','')}" for r in recs] or ["- 없음"]
    if dups:
        lines += ["", "## 중복 의심", *dups]
    lines += ["", "## 추가 비용",
              "- 이 스크립트는 결제·유료 API·외부 발송을 하지 않는다.",
              "- API 키 환경변수는 자식 프로세스에서 " + ("제거하지 않았음(--allow-api-key 사용)" if allow_api_key else "제거했음 → 구독/계정 로그인 한도 안에서만 동작"),
              "- 각 도구의 구독 사용량(ChatGPT 플랜, Claude 플랜, Google 계정 한도)은 소모될 수 있음."]
    return "\n".join(lines) + "\n"


def cmd_run(args) -> int:
    cfg = load_tools_config()
    started = now()
    run_id = started.strftime("%Y-%m-%d_%H%M%S")
    run_dir = RUNS / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    today = started.strftime("%Y-%m-%d")

    args.print = False
    check = cmd_check(args)
    (run_dir / "toolcheck.json").write_text(json.dumps(check, ensure_ascii=False, indent=2), encoding="utf-8")
    checks = {t["tool"]: t for t in check["tools"]}

    profile = (CONFIG / "profile.md").read_text(encoding="utf-8")
    digest = memory_digest()
    ledger_before = read_ledger()
    results: dict = {}
    for stage in cfg["stages"]:
        tool_cfg = cfg["tools"][stage["tool"]]
        max_input = None if tool_cfg["stdin"] else max(2000, (ARG_PROMPT_LIMIT - 12000) // max(1, len(stage["inputs"])))
        prompt = build_prompt(stage, results, profile, digest, today, max_input)
        print(f"[{now():%H:%M:%S}] {stage['id']} ({tool_cfg['label']}) 실행 중...", flush=True)
        info = run_stage(stage, tool_cfg, checks[stage["tool"]], run_dir, prompt, args.allow_api_key, args.dry_run)
        results[stage["id"]] = info
        print(f"           → {info['status']} {info.get('error','')}", flush=True)

    synth = results.get("04_synthesis", {})
    recs, dups = [], []
    if synth.get("status") == "success":
        recs = extract_recommendations(synth["output"])
        dups = duplicate_warnings(recs, ledger_before)
        report = synth["output"] + "\n\n---\n## 부록: 실행 상태 (스크립트 자동 기록)\n\n" + "\n".join(status_table(results, cfg["stages"]))
        if dups:
            report += "\n\n### 이전 추천과 중복 의심\n" + "\n".join(dups)
        if not recs:
            report += "\n\n> 경고: 종합 결과에서 누적 기록용 JSON을 찾지 못해 추천 누적 기록을 갱신하지 않았음."
    else:
        report = mechanical_report(run_id, results, cfg["stages"])
    (run_dir / "REPORT.md").write_text(report, encoding="utf-8")

    if recs and not args.dry_run:
        MEMORY.mkdir(exist_ok=True)
        with LEDGER.open("a", encoding="utf-8") as f:
            for r in recs:
                r = {"date": today, "run_id": run_id, "source": "04_synthesis/codex", **r}
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    summary = chatgpt_summary(run_id, run_dir, check, results, cfg["stages"], recs, dups, args.allow_api_key)
    (run_dir / "CHATGPT_SUMMARY.md").write_text(summary, encoding="utf-8")

    meta = {"run_id": run_id, "started_at": started.isoformat(timespec="seconds"),
            "finished_at": now().isoformat(timespec="seconds"), "dry_run": args.dry_run,
            "allow_api_key": args.allow_api_key,
            "stages": {k: {kk: vv for kk, vv in v.items() if kk != "output"} for k, v in results.items()},
            "recommendations_recorded": len(recs) if not args.dry_run else 0}
    (run_dir / "run.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    if not args.dry_run:
        with RUN_HISTORY.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"run_id": run_id, **{k: v["status"] for k, v in results.items()}}, ensure_ascii=False) + "\n")
    (RUNS / "LATEST.txt").write_text(run_id + "\n", encoding="utf-8")

    print(f"\n결과 폴더: {run_dir}\n보고서: {run_dir / 'REPORT.md'}\nChatGPT 요약: {run_dir / 'CHATGPT_SUMMARY.md'}")
    return 0 if all(v["status"] == "success" for v in results.values()) else 2


def cmd_experiment(args) -> int:
    new = not EXPERIMENTS.exists() or EXPERIMENTS.stat().st_size == 0
    with EXPERIMENTS.open("a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=EXPERIMENT_FIELDS)
        if new:
            w.writeheader()
        w.writerow({"date": args.date or now().strftime("%Y-%m-%d"), "recommendation_id": args.id,
                    "action": args.action, "metric": args.metric, "result": args.result,
                    "decision": args.decision, "note": args.note or ""})
    print(f"기록됨: {EXPERIMENTS}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="매일 수익 기회 조사 시스템")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="도구 설치·로그인·비대화형 지원 확인")
    c.add_argument("--probe", action="store_true", help="Antigravity 로그인 확인을 위해 짧은 호출 1회 실행")
    r = sub.add_parser("run", help="4단계 조사 1회 실행")
    r.add_argument("--dry-run", action="store_true", help="도구를 호출하지 않고 프롬프트와 폴더 구조만 생성")
    r.add_argument("--probe", action="store_true", help=argparse.SUPPRESS)
    r.add_argument("--allow-api-key", action="store_true",
                   help="API 키(종량제) 인증 사용 허용. 기본은 금지 — 유료 API 신규 사용을 막기 위함")
    e = sub.add_parser("experiment", help="실험 결과 기록")
    e.add_argument("--id", required=True, help="추천 ID (예: R-3x3-camp)")
    e.add_argument("--action", required=True, help="실행한 검증 행동")
    e.add_argument("--metric", required=True, help="판정 지표 (예: 설문 응답 수)")
    e.add_argument("--result", required=True, help="실제 결과 (예: 12명 중 5명 관심)")
    e.add_argument("--decision", required=True, choices=["continue", "pivot", "stop"])
    e.add_argument("--note")
    e.add_argument("--date")
    args = ap.parse_args()
    return {"check": lambda: (cmd_check(args), 0)[1], "run": lambda: cmd_run(args),
            "experiment": lambda: cmd_experiment(args)}[args.cmd]()


if __name__ == "__main__":
    sys.exit(main())

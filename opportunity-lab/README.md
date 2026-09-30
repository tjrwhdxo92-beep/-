# Opportunity Lab — 매일 수익 기회 조사 시스템

블락커스 앱 프로젝트와 **분리된** 사용자 소유 작업 폴더. 세 개의 AI CLI가 순서대로 협업한다.

| 단계 | 도구 | 역할 | 지시문 |
|---|---|---|---|
| 01_research | OpenAI Codex CLI (`codex exec`) | 최신 자료로 수요·경쟁·가격 조사 | `prompts/01_openai_research.md` |
| 02_critique | Claude Code (`claude -p`) | 사업안 반박, 수익 계산 검증, 개선 | `prompts/02_claude_critique.md` |
| 03_feasibility | Google Antigravity CLI (`agy -p`) | 개발·자동화 구현 가능성, 운영비 | `prompts/03_antigravity_feasibility.md` |
| 04_synthesis | OpenAI Codex CLI (`codex exec`) | 종합, 최종 추천 1개 + 예비 2개 | `prompts/04_openai_synthesis.md` |

모든 단계 앞에는 `prompts/00_common_rules.md`(사실/가정 태그, 근거 없는 수익 금지, 보고서 필수 항목)와
`config/profile.md`(사용자 조건), 누적 기록 요약이 자동으로 붙는다.

## 폴더 구조
```
opportunity-lab/
├─ config/profile.md        사용자 조건 (직접 수정. 수강생 수·수강료 등 확인 값 추가)
├─ config/tools.json        CLI별 실행 명령·플래그·시간제한 (버전 변경 시 여기만 수정)
├─ prompts/                 역할별 지시문
├─ memory/
│  ├─ recommendations.jsonl 이전 추천 누적 (종합 단계 JSON에서 자동 추가)
│  ├─ experiments.csv       실험 결과 (사용자가 기록 → 다음 실행에 반영)
│  └─ run_history.jsonl     실행별 단계 성공/실패 기록
├─ runs/<날짜_시각>/
│  ├─ REPORT.md             최종 보고서 (종합 실패 시: 상태표 + 실제 응답 원문만)
│  ├─ CHATGPT_SUMMARY.md    ChatGPT에 붙여 넣을 요약
│  ├─ 0N_<단계>.md          각 도구의 실제 응답 원문 (성공한 단계만 생성)
│  ├─ prompts/              각 단계에 실제로 보낸 프롬프트
│  ├─ logs/                 종료 코드·stderr (토큰/키/이메일 가림)
│  ├─ toolcheck.json, run.json
└─ scripts/
   ├─ lab.py                오케스트레이터 (Python 표준 라이브러리만)
   ├─ check-tools.ps1       설치·로그인 확인
   ├─ run-once.ps1          1회 실행
   └─ register-daily-task.ps1  매일 자동 실행 등록 (아직 실행하지 않음)
```

## Windows PC 설정 (처음 1회)
```powershell
# 1) 작업 폴더 받기 (블락커스 프로젝트 폴더 밖에)
git clone https://github.com/tjrwhdxo92-beep/- "$env:USERPROFILE\opportunity-lab-repo"
cd "$env:USERPROFILE\opportunity-lab-repo\opportunity-lab"

# 2) Python 없으면
winget install Python.Python.3.12

# 3) CLI 설치 (공식 설치 명령)
irm https://claude.ai/install.ps1 | iex                                     # Claude Code
powershell -ExecutionPolicy ByPass -c "irm https://chatgpt.com/codex/install.ps1 | iex"   # Codex CLI
irm https://antigravity.google/cli/install.ps1 | iex                        # Antigravity CLI (agy)

# 4) 각 CLI를 한 번씩 대화형으로 실행해 계정 로그인 (API 키 말고 구독 계정으로)
claude        # /login
codex         # Sign in with ChatGPT
agy           # Google 로그인 (브라우저)

# 5) 확인
powershell -ExecutionPolicy Bypass -File scripts\check-tools.ps1 -Probe
```

## 실행
```powershell
powershell -ExecutionPolicy Bypass -File scripts\run-once.ps1           # 실제 1회 실행
powershell -ExecutionPolicy Bypass -File scripts\run-once.ps1 -DryRun   # 도구 호출 없이 프롬프트만 생성
```
종료 코드: 0 = 4단계 모두 성공, 2 = 일부 실패(실패 내용은 REPORT.md 상태표).

## 실험 결과 기록 (중복 추천 줄이기)
오늘 한 검증 행동의 결과를 기록하면 다음 실행의 모든 단계가 참고한다.
```powershell
py -3 scripts\lab.py experiment --id R-3x3-clinic --action "학부모 단톡방 수요 설문" `
   --metric "신청 의사" --result "24명 중 7명" --decision continue
```
`--decision`: `continue` / `pivot` / `stop`. `stop`된 아이디어는 새 근거 없이 다시 추천하지 않도록 지시되어 있다.

## 안전 장치
- **유료 API 차단**: `OPENAI_API_KEY`, `CODEX_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY` 등은 자식 프로세스에서 제거한다.
  로그인 방식이 API 키로 확인되면 해당 단계는 `blocked_paid_api`로 기록하고 실행하지 않는다. (`--allow-api-key`로만 해제)
- **읽기 전용**: Codex는 `--sandbox read-only`, Claude는 `WebSearch,WebFetch` 도구만 허용. Antigravity는 권한 자동 승인 플래그를 쓰지 않는다.
- **지어낸 의견 금지**: 실패한 단계는 파일을 만들지 않고, 다음 단계 프롬프트에 "결과 없음, 추측 금지"로 전달된다.
- **외부 발송 없음**: 보고서는 로컬 파일로만 저장된다.

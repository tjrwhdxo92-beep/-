# ChatGPT 전달용 요약 (2026-09-30)

## 1. 설치·연결 확인 결과
**중요:** 이 작업은 사용자의 Windows PC가 아니라 Claude Code 클라우드 컨테이너(Linux)에서 실행됐다.
따라서 아래 결과는 **Windows PC의 상태가 아니다.** PC 상태는 PC에서 `scripts\check-tools.ps1 -Probe` 를 실행해 확인해야 한다.

| 도구 | 컨테이너 설치 | 버전 | 로그인 | 공식 비대화형 실행 |
|---|---|---|---|---|
| Claude Code | 예 | 2.1.285 | 로그인됨 (OAuth, API 키 아님) | `claude -p` (`--print`) — 도움말에서 확인 |
| Codex CLI | 아니오 | - (npm 최신 0.159.2) | 확인 불가 | `codex exec` — 공식 소스(openai/codex exec/src/cli.rs)에서 확인 |
| Antigravity CLI | 아니오 | - | 확인 불가 | `agy -p` (`--print`) — 공식 README/커뮤니티 문서. 로그인 상태 확인용 비대화형 명령은 공식 문서에 없음 → 짧은 호출(`--probe`)로 확인 |

- 컨테이너 네트워크 정책 때문에 developers.openai.com, antigravity.google 공식 문서 사이트는 직접 열 수 없었다. GitHub에 공개된 공식 저장소와 웹 검색 결과로 대신 확인했다.
- 비밀번호·토큰은 출력하지 않았다. 로그에서는 키/토큰/이메일 형태 문자열을 자동으로 가린다.

## 2. 작업 폴더 경로
- GitHub 저장소: `tjrwhdxo92-beep/-`, 브랜치 `ccr-b28c2ea6-n5om81`, 폴더 `opportunity-lab/`
- Windows PC 권장 위치: `%USERPROFILE%\opportunity-lab-repo\opportunity-lab` (블락커스 앱 폴더 밖에 둘 것)

## 3. 구현 내용
- 역할별 지시문 4개와 공통 규칙: 사실/가정 태그, 근거 없는 예상 수익 금지, 보고서 필수 8개 항목
- `scripts/lab.py`: 도구 확인, 4단계 순차 실행, 실패 기록, 보고서·ChatGPT 요약 생성, 추천 누적 기록과 중복 경고, 실험 결과 기록
- Windows용 PowerShell 래퍼: `check-tools.ps1`, `run-once.ps1`, `register-daily-task.ps1`(자동 실행 등록용, 아직 실행하지 않음)

## 4. 1회 실행 결과 (runs/2026-09-30_133844)
| 단계 | 결과 |
|---|---|
| 01 OpenAI 조사 (Codex) | **실패**: 컨테이너에 codex 미설치 |
| 02 Claude 검토 | **성공**: 앞 단계 결과가 없다고 명시하고, 반박 체크리스트·판정 기준·확인할 값 5개를 작성함. 아이디어는 지어내지 않음 |
| 03 Antigravity 검토 | **실패**: agy 미설치 |
| 04 OpenAI 종합 (Codex) | **실패**: codex 미설치 → **최종 추천 없음** |

- 추천이 없어서 누적 기록(recommendations.jsonl)에는 아무것도 추가하지 않았다.
- 성공 경로(4단계 모두 응답, 누적 기록, 중복 경고, 실험 기록)는 임시 복사본에서 가짜 CLI로 따로 동작을 확인했다. 이 결과는 저장소에 넣지 않았다.

## 5. 추가 비용
- 결제, 유료 API 신규 사용, 외부 발송: **없음**
- Claude 구독 사용량이 조금 소모됨: 짧은 `claude -p` 호출 3회(실제 1회 실행에서 1회, 검증용 시뮬레이션에서 2회)
- 스크립트는 API 키 환경변수를 자식 프로세스에서 제거하고, API 키 인증이 확인되면 그 단계를 실행하지 않는다.

## 6. 매일 자동 실행·휴대폰 보고를 위해 남은 설정
1. PC에 Python, Codex CLI, Antigravity CLI 설치. Claude Code 설치 여부도 확인.
2. 세 CLI 모두 구독 계정으로 로그인한 뒤 `check-tools.ps1 -Probe` 실행 → `run-once.ps1` 로 4단계가 모두 success 인지 확인.
3. `config/profile.md` 에 수강생 수, 수강료, 대관료, 블로그·앱 지표, 주당 가능 시간, 초기 자금 한도 입력.
4. `register-daily-task.ps1 -Time 07:30` 으로 작업 스케줄러에 등록. PC가 켜져 있고 사용자가 로그인해 있어야 함.
5. 휴대폰 보고 방식 선택 (아직 아무것도 설정하지 않음). 셋 다 외부 전송이므로 사용자 승인 뒤에 설정:
   - (a) 실행 후 `runs/` 를 비공개 GitHub 저장소에 push → GitHub 앱에서 확인 (추가 비용 없음)
   - (b) 텔레그램 봇으로 REPORT 요약 전송 (무료, 봇 토큰 필요)
   - (c) 보고서 폴더를 OneDrive/Google Drive 동기화 폴더에 저장
6. 실험 결과를 매일 `lab.py experiment ...` 로 기록해야 중복 추천이 줄어든다.

# Multi-Agent Business Assistant
**기업 업무 자동화 및 AI 에이전트 개발 교육용 로컬 실습 프로젝트** · v0.3.0

기업 업무 시나리오를 LangGraph로 분기·병렬 처리하고, 결과 근거와 수치를 검토한 후 승인된 보고서를 다운로드하는 교육용 프로토타입입니다. 실제 기업 데이터나 API 키 없이 실행할 수 있습니다. 전문 역할은 결정론적 Python 함수이며 실제 LLM 추론은 수행하지 않습니다.

![업무 시작](docs/screenshots/01-home.png)

## 주요 기능

- 10개 역할, 12개 합성 업무 시나리오(예산, 감사, 발전설비, 교육기획, 기술동향, KPI, 회의록, 사업계획, 시장, 규정, VOC, 종합보고)
- LangGraph Supervisor → 전문 역할 병렬 분기 → 문서 조합 → QA → 로컬 승인
- 근거 ID 및 계산 검증, 제한된 키워드 검색, 작업 예산 제한, 모의 장애 주입 및 제한된 재시도
- SQLite 실행 기록 및 LangGraph 동기식 영속 체크포인터(직접 구현), 단계별 정지·재개, 승인 대상 해시 검사
- 로컬 프로필(선택): scrypt 비밀번호 검증, 세션 재로그인 후 기존 실행 기록 복원
- TXT/MD/CSV 합성 문서 업로드 및 TF-IDF 희소 벡터 검색, 출처 위치·근거 ID 표시
- 모델 연동 준비: 호출 허용 여부 및 구조화 응답 계약 검증용 주입형 게이트웨이(실제 외부 전송 미구현)
- Markdown, CSV, JSON, Excel, Word, PowerPoint, PDF 7종 내보내기
- 교육생 디버깅용 구조화된 진단 JSON

## Windows 실행

Python 3.12 설치 후 ZIP 전체를 압축 해제합니다. 압축 해제된 **app.py가 있는 폴더**에서 `START_WINDOWS.bat`를 실행하거나 PowerShell에서 아래 명령을 한 줄씩 실행하세요. 관리자 권한은 필요하지 않습니다.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install ".[ui,dev]"
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1
```

브라우저에서 http://127.0.0.1:8501 을 엽니다. 기본 모드는 오프라인(프로그램의 외부 API 호출 없음)입니다. 최초 의존성 설치에는 인터넷이 필요할 수 있습니다. Python 3.11 사용자는 첫 줄만 `py -3.11 -m venv .venv`로 바꾸세요.

**macOS/Linux**
```bash
python3 -m venv .venv
.venv/bin/python -m pip install ".[ui,dev]"
.venv/bin/python -m streamlit run app.py --server.address 127.0.0.1
```

## 검증 실행
```powershell
.\.venv\Scripts\python.exe -m business_assistant --list
.\.venv\Scripts\python.exe -m business_assistant --scenario BUS-01 --offline
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check .
```

CLI는 결과 미리보기만 제공하며 승인이나 외부 작업을 하지 않습니다.

## 실습 순서
1. 업무 시작 → BUS-01 선택 → 업무 실행
2. 단계별 실행을 선택했다면 실행 센터에서 다음 단계 실행을 2회 눌러 역할별 이벤트 확인
3. 근거 및 승인에서 수치·근거 확인 → 승인
4. 결과물 형식 선택 → 다운로드
5. 오류 재현 모드에서 인증 오류, 호출 제한 등 비교
6. 문서 검색 실습: 합성 TXT/MD/CSV 파일 1개(UTF-8, 최대 256 KiB) 또는 내장 샘플에서 키워드 검색
7. 선택사항: 사이드바 로컬 프로필에서 가상 별칭을 등록하고 로그인. 프로필로 시작한 실행만 재로그인 시 복원 가능. 기존 게스트 실행은 이전되지 않음.


![근거 및 승인](docs/screenshots/03-approval.png)

## 구성
| 경로 | 설명 |
|---|---|
| app.py | Streamlit 사용자 인터페이스 |
| business_assistant/agents | 전문 역할·문서 조합·QA |
| business_assistant/workflows | LangGraph 분기 및 오류 처리 |
| business_assistant/data | 합성 업무 자료 |
| business_assistant/rag | 범위 제한 키워드 및 TF-IDF 희소 벡터 검색 |
| business_assistant/providers | 모의 장애 주입 및 주입형 모델 계약 |
| business_assistant/security | 도구 정책·마스킹·해시 |
| business_assistant/storage | SQLite 실행 상태·체크포인트·로컬 프로필 |
| business_assistant/tools | 계산·파일 검증·내보내기 |
| tests | 기능·장애·보안·화면 테스트 |
| docs | 설계·실습·검증 자료 |

## 문서 및 검증
- [설계](docs/architecture.md)
- [실습 교안](docs/lab-guide-ko.md)
- [검증 보고서](docs/evaluation.md)
- [보안 한계](SECURITY.md)
- [직접 의존성 정보](THIRD_PARTY_NOTICES.md)

## 한계와 다음 개발 단계
이 버전은 단일 로컬 작업공간 교육용입니다. 실제 LLM/MCP/외부 커넥터 연동, 신경망 임베딩/벡터 DB, 사용자 문서를 업무 보고서에 자동 합성, PDF/DOCX/XLSX 업로드, 기업 인증·RBAC·암호화·다중 테넌트는 미구현입니다. 동기식 체크포인터는 프로젝트 자체 구현으로 공식 SQLite saver 패키지가 아니며, 비동기 작업 및 범용 하위그래프는 지원 범위 밖입니다. 취소는 단계 경계에서 협력적으로 적용됩니다. 프로필 재로그인은 이전 프로필 실행 기록 복원이며 브라우저의 미저장 화면 상태 복원은 아닙니다. 기존 v0.2 데이터는 마이그레이션하지 않고 새 폴더에서 실행하십시오. GitHub Actions 구성은 제공하나 원격 실행은 확인하지 않았습니다. 실제 기업 업무 자동 실행용으로 사용하지 마십시오.

라이선스: Apache-2.0 (공개 전 저장소 소유자 최종 확인 대상).

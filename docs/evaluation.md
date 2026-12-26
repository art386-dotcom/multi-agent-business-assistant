# Multi-Agent Business Assistant v0.3.0 고도화 및 검증 보고서
검증일: 2026-12-26 (한국 시간). GitHub 생성·게시·push 및 외부 LLM API 호출 미실시.

## 개선 및 검증
| 단계 | 개발·검증 범위 | 결과 |
|---|---|---|
| 1 회귀 | 이전 v0.2.0 125개 테스트 재실행, 기존 폴더 보존 | 통과 |
| 2 영속 상태 | LangGraph BaseCheckpointSaver 구현, SQLite 스냅샷/쓰기 저장, 12개 시나리오 재개, 8개 장애 모드, 실제 subprocess 강제 종료 및 복구 | 통과 |
| 3 보안 | scrypt 로컬 프로필 및 재로그인, 5회 실패 시 30초 차단, 동시 실행/복구 guard, 동시 승인 및 취소 경합, 근거 범위 및 비밀 패턴 | 통과 |
| 4 문서 검색 | UTF-8 TXT/MD/CSV, 파일 크기/이진/헤더 검증, 안정 근거 ID, 문자 위치, TF-IDF 희소 벡터 및 코사인 검색 | 통과 |
| 5 모델 연동 준비 | 주입형 callable, 기본 호출 차단, 엄격 응답 계약 및 근거 ID 검사(가짜 transport 사용) | 통과 |
| 6 브라우저 | 실제 Chromium 단계별 실행, 승인, Markdown 다운로드, 실제 업로드 검색, 로컬 프로필 등록·로그아웃·재로그인 | 통과 |
| 7 패키지 | Ruff, pytest, pip check, wheel 빌드/별도 설치, CLI·단계 실행 | 통과 |

최종 소스 테스트 197개 통과(기존 125 + 신규 72), 0개 실패, 1개 경고. 기존 test_ui는 새 화면에서 버튼을 정확히 찾도록 수정했습니다. 경고는 anyio pytest 플러그인의 CallSpec2 이름 변경 예정 경고이며 애플리케이션 실패가 아닙니다.

### 발견 후 수정한 문제
- CLI의 execute import 경로가 service 개편 이후 깨짐: 실제 설치 wheel 시험으로 발견, workflows.graph에서 가져오도록 수정, 목록/정상/오류 CLI 회귀 테스트 3개 추가. 최종 wheel 재빌드 및 별도 설치 후 재시험 통과.
- 로컬 프로필 UI 테스트에서 form radio 선택 후 즉시 별도 rerun으로 선택이 초기화되는 테스트 문제: 입력과 제출을 함께 실행하도록 수정. 실제 Chromium 프로필 등록/로그인 확인.
- VOC 총합만 검사하던 품질 검증: 개별 항목까지 확인. 역할 중복 거절.
- CSV 중복/빈 헤더 거절, Bearer 패턴 감지 추가.
- Streamlit width 매개변수 경고 제거, 사용 버전 범위 조정.

## 실행 환경
Linux Python 3.12.16, 기존 검증용 가상환경. LangGraph 1.3.6 / langgraph-checkpoint 4.4.2 / Streamlit 1.69.0 / Pydantic 2.13.4. 패키지 pip check 충돌 없음. wheel을 별도 대상 디렉터리에 설치하여 소스 밖에서 CLI PREVIEW_ONLY 및 PAUSED → AWAITING_APPROVAL 실행 확인. 나머지 직접 의존성 버전은 requirements-verified.txt 참조. 의존성 전체를 새 인터넷 환경에서 설치하지 않았음.

## 검증 범위와 한계
- 실제 LangGraph 그래프와 동기식 BaseCheckpointSaver 계약을 사용. 공식 langgraph-checkpoint-sqlite 패키지가 아니라 고정 그래프용 자체 구현체. 비동기·범용 하위그래프, 운영 내구성 및 exactly-once 미보장.
- 모델 역할은 결정론적 Python 함수. 외부 네트워크 transport, 실제 LLM/MCP SDK, 실제 사용자 승인과 API 실행 연동은 구현/검증하지 않음. gateway는 계약 및 기본 거부 테스트용 직접 주입 인터페이스.
- 문서 검색은 TF-IDF 희소 벡터이며 신경망 임베딩 또는 벡터 DB 아님. 사용자 자료 업로드는 합성 TXT/MD/CSV 1개, 최대 256 KiB; 실제 보고서 자동 작성에 연결하지 않음. 모든 PII/인젝션을 검출한다고 보장하지 않음.
- SQLite 평문 데이터, 로컬 프로필은 해시 검증만 제공하며 기업 SSO/RBAC, 암호화, 다중 테넌트, 운영 침투 검증 미실시. 프로필로 시작한 실행만 재로그인 시 접근 가능. 게스트 기록은 새 세션에서 복원 불가. 취소는 단계 경계에서 협력적으로 적용.
- 외부 의존성 전수 취약점·라이선스 검사, Windows 실기기·Python 3.11·GitHub Actions 원격 실행, 모든 Office 문서 시각 렌더링 미검증.
- 실습 교안과 실제 화면 7장 제공. 동영상 미제작. 공개 전 라이선스 및 배포 범위 최종 승인 필요. 공개 저장소 미생성.

# Android TC SLM

앱 설계 자료에서 테스트 케이스의 사전조건·수행 절차·기대 결과를 작성하는 로컬 워크벤치입니다. 별도의 Android 화면 판단 실험에서는 **Generation**과 **Execute**를 분리해 원본 Qwen3.5-2B, 공개 ImaJev, 자체 QLoRA를 비교했습니다.

## localhost에서 실행

Python 3.12가 설치된 Mac에서 프로젝트를 내려받고, 프로젝트 폴더에서 실행합니다.

```sh
zsh fine-tuning/workbench/Start.command
```

브라우저에서 [localhost:8878](http://127.0.0.1:8878/)을 엽니다. 앱 이름과 [예약 앱 설계 샘플](datasets/examples/reservation-flow.json)을 입력하고 TC 분석, 등록, CSV 내보내기를 확인합니다. JSON·앱 설명 데모에 모델 설치나 기기 연결은 필요하지 않습니다. 이미지·PDF에서 문구를 추출하려면 macOS의 Swift 컴파일 도구가 필요합니다.

## 로컬 실험 화면

2026-12-14에 이 Mac의 실험 환경에서 다음 기능을 확인했습니다.

| 화면 | 확인할 수 있는 내용 |
| --- | --- |
| `8877` 테스트 케이스 | 원본 32,106행 검색, 앱·플랫폼·학습 분할 필터, 등록·실행 목록과 원본 TC 50건의 화면 평가 193행 |
| `8877` 전체 실험·Figma | 실험 기록 53건, Figma 클릭 전환 151건과 설계 PDF TC 23건. 저장된 Figma 주소로 원본 프레임·클릭 대상·도착 화면을 찾고 작성한 TC 문장과 비교 |
| `8878` TC와 PDF 근거 연결 | CSV·XLSX와 PDF를 올려 페이지 번호와 문구를 대조하고, 검토 상태와 결과 CSV를 확인 |

위 화면은 별도로 구성한 Mac의 로컬 실험 환경에 있습니다. 이 저장소를 내려받아 시작하는 시연은 위의 `8878` 예약 앱 기본 워크벤치입니다. `8877` 대시보드와 `8878`의 TC·PDF 연결 화면을 실행하려면 해당 로컬 확장이 필요합니다. [데이터와 공개 원자료](datasets/README.md#원본-tc와-평가-입력) · [검증 결과](results/README.md#로컬-화면-검증)

| 구성 | 내용 |
| --- | --- |
| [datasets](datasets/README.md) | 시연용 입력과 전체 데이터 구성 |
| [fine-tuning](fine-tuning/README.md) | 모델 설치, 워크벤치 코드, 학습·평가 진입점 |
| [results](results/README.md) | Baseline·QLoRA·에뮬레이터 비교 요약 |
| [TestClaw-M Runner 개발 이력](docs/testclaw-m/README.md) | 설치·기기 준비, TC 관리, 생성·재실행, 실제 검증 범위 |
| [TestClaw-Dev 후속 연동 계획](docs/testclaw-dev/README.md) | 프로젝트 소개, Runner 구성, Dev·M 주소와 검증 계획 |

전체 제출 ZIP에는 학습·평가 데이터, 자체 어댑터, 보관된 검증 증거와 발표 자료가 있습니다. 전체 실험을 재현할 때는 별도로 전달된 과제 ZIP의 디렉터리 구조를 사용합니다. 실제 앱 상태 검증과 워크벤치의 절차 정제 결과는 각각 기록합니다.

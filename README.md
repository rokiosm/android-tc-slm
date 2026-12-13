# Android TC SLM

앱 설계 자료에서 테스트 케이스의 사전조건·수행 절차·기대 결과를 작성하는 로컬 워크벤치입니다. 별도의 Android 화면 판단 실험에서는 **Generation**과 **Execute**를 분리해 원본 Qwen3.5-2B, 공개 ImaJev, 자체 QLoRA를 비교했습니다.

## localhost에서 실행

Python 3.12가 설치된 Mac에서 프로젝트를 내려받고, 프로젝트 폴더에서 실행합니다.

```sh
zsh fine-tuning/workbench/Start.command
```

브라우저에서 [localhost:8878](http://127.0.0.1:8878/)을 엽니다. 앱 이름과 [예약 앱 설계 샘플](datasets/examples/reservation-flow.json)을 입력하고 TC 분석, 등록, CSV 내보내기를 확인합니다. JSON·앱 설명 데모에 모델 설치나 기기 연결은 필요하지 않습니다. 이미지·PDF에서 문구를 추출하려면 macOS의 Swift 컴파일 도구가 필요합니다.

| 구성 | 내용 |
| --- | --- |
| [datasets](datasets/README.md) | 시연용 입력과 전체 데이터 구성 |
| [fine-tuning](fine-tuning/README.md) | 모델 설치, 워크벤치 코드, 학습·평가 진입점 |
| [results](results/README.md) | Baseline·QLoRA·에뮬레이터 비교 요약 |

전체 제출 ZIP에는 학습·평가 데이터, 자체 어댑터, 보관된 검증 증거와 발표 자료가 있습니다. 전체 실험을 재현할 때는 별도로 전달된 과제 ZIP의 디렉터리 구조를 사용합니다. 실제 앱 상태 검증과 워크벤치의 절차 정제 결과는 각각 기록합니다.

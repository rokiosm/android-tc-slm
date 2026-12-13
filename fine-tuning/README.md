# 실행·학습·평가

## 워크벤치

`zsh fine-tuning/workbench/Start.command`로 [localhost:8878](http://127.0.0.1:8878/)을 엽니다. Swift 도구가 설치되지 않은 Mac에서 사진이나 PDF를 분석하려면 `xcode-select --install`을 먼저 실행합니다.

| 단계 | 위치 |
| --- | --- |
| localhost API | [server.py](workbench/server.py) |
| 설계 추출·검색 | [evidence.py](workbench/evidence.py) · [extract.swift](workbench/extract.swift) |
| TC 정제·저장 | [design.py](workbench/design.py) · [model_worker.py](workbench/model_worker.py) |
| 학습·모델별 평가 | [train.py](train.py) · [evaluate.py](evaluate.py) |
| 원본 색인·평가 패널·저장 명령·Appium | [workflows](workflows/) |
| 실험 증거 검산 | [verify.py](verify.py) |

## 로컬 Qwen 사용

Apple Silicon Mac에서 Python 3.12 가상 환경을 만들고, 공개 Qwen 기반 모델을 고정 판본으로 준비합니다. 최초 설치와 다운로드에는 인터넷 연결이 필요합니다.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r fine-tuning/requirements.txt
.venv/bin/python -B fine-tuning/prepare_model.py
zsh fine-tuning/workbench/Start.command
```

## 전체 실험 재현

별도로 전달되는 전체 과제 ZIP에 저장된 학습 분할, 자체 어댑터, 화면 증거와 결과가 있습니다. 해당 ZIP을 푼 프로젝트 폴더에서 다음 명령을 실행해 보관 자료를 검산합니다.

```sh
python3.12 -B fine-tuning/verify.py
```

같은 폴더에서 새 학습·추론을 실행할 때는 `train.py --help`와 `evaluate.py --help`를 참고합니다. 원본 모델과 공개 ImaJev의 라이선스를 함께 보관합니다. [Qwen 기반 모델 라이선스](checkpoints/Qwen-LICENSE.txt) · [ImaJev 라이선스](vendor/ImaJev-LICENSE)

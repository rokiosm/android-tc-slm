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

## Mac 실험 환경의 확장 화면

기존 실험 환경이 설치된 Mac에서는 `http://127.0.0.1:8877/#tc-catalog`에서 원본 TC를, `http://127.0.0.1:8877/#experiments`에서 실험 기록과 Figma 근거를 엽니다. Figma 주소 검색은 보관된 파일·프레임을 사용합니다. 평가 행이 있는 TC는 후보, 기준 정답, 모델 선택과 보류 결과를 볼 수 있습니다.

같은 환경의 `http://127.0.0.1:8878/#linkage`에서는 TC CSV·XLSX와 PDF를 비교합니다. PDF 페이지와 근거 문구를 표시하며 결과 CSV를 내려받을 수 있습니다. 비교 기능은 PDF 32 MiB까지 지원합니다. 20쪽을 초과하는 문서는 `34-55`처럼 연속 30쪽 이하의 범위를 지정합니다. XLSX 처리에는 `openpyxl`이 필요합니다. 이 저장소의 기본 런처로는 위 첫 절의 기본 워크벤치를 시연할 수 있습니다.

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

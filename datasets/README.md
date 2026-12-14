# 데이터

[예약 앱 샘플](examples/reservation-flow.json)은 워크벤치 동작을 시연하기 위해 만든 화면 전환 자료입니다.

| 실험 자료 | 전체 과제 ZIP에서의 범위 |
| --- | --- |
| 2차 Execute | Train 57행, Validation 12행, 별도 시계·연락처 Test 46판정 |
| 3차 이중언어 | Train 129행, Validation 24행, 대응 Test 34행 |
| TC 검색 실험 | CSV 11개 32,106행. Generation·Execute는 별도로 색인 |

## 원본 TC와 평가 입력

- 원본 **32,106행**은 CSV 11개의 행을 보존한 수입니다. 플랫폼이 `Android`로 표시된 행은 **6,062행**입니다. 원본 상세에는 TC ID, 기능 분류(Depth), 요구사항 ID, 우선순위, 사전조건·절차·기대 결과가 표시됩니다. 원문에 없는 값은 미기재로 둡니다.
- 화면 평가 **193행**은 원본 TC **50건**에서 파생됐습니다. 조작 후보가 있는 화면과 제거된 화면, 실행 전후 상태, 한·영 변형이 포함됩니다. `FOSSIFY-NOTES-001`에는 고정 평가 입력 5행이 연결됩니다.
- 설계 TC **174건**은 공개 Figma 클릭 전환 151건과 Now in Android 설계 PDF 23건입니다. Figma 주소로 보관한 프레임을 찾고, 출발 화면·조작 대상·도착 화면을 사전조건·절차·기대 결과와 나란히 볼 수 있습니다. [VIS-to-APP-Bench](https://huggingface.co/datasets/JunJiaGuo/VIS-to-APP-Bench) · [Now in Android 설계 PDF](https://github.com/android/nowinandroid/blob/main/docs/Now-In-Android-Design-File.pdf)
- 2026-12-14 확인한 로컬 등록 화면에는 Runner 실행 연결 1건과 검토·분할용 CSV 등록 16건이 있었습니다.

실제 화면 관측, 설계상 전환, 합성 관측을 구분했습니다. 원본·번역·관측 변형은 계보 단위로 분할했습니다. 전체 매니페스트와 고정 평가 행은 과제 ZIP의 `datasets/`에서 확인할 수 있습니다.

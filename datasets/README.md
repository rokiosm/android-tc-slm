# 데이터

[예약 앱 샘플](examples/reservation-flow.json)은 워크벤치 동작을 시연하기 위해 만든 화면 전환 자료입니다.

| 실험 자료 | 전체 과제 ZIP에서의 범위 |
| --- | --- |
| 2차 Execute | Train 57행, Validation 12행, 별도 시계·연락처 Test 46판정 |
| 3차 이중언어 | Train 129행, Validation 24행, 대응 Test 34행 |
| TC 검색 실험 | CSV 11개 32,106행. Generation·Execute는 별도로 색인 |

실제 화면 관측, 설계상 전환, 합성 관측을 구분했습니다. 원본·번역·관측 변형은 계보 단위로 분할했습니다. 전체 매니페스트와 고정 평가 행은 과제 ZIP의 `datasets/`에서 확인할 수 있습니다.

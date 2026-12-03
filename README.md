# 국회의원 지역구 인구와 표의 등가성 분석

## 실행
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Streamlit Community Cloud 배포
1. 이 폴더의 파일을 GitHub 저장소 루트에 업로드합니다.
2. Streamlit Community Cloud에서 해당 저장소와 `app.py`를 선택해 배포합니다.
3. 이 앱은 NEC API 키를 사용하지 않습니다. 비밀키를 Secrets에 넣을 필요가 없습니다.

## 포함 데이터
- 제18·19대는 기존 경향을 반영해 정리한 값입니다.
- `data/election_history_summary.csv`: 제20·21·22대 총선 요약
- `data/election_voters_national.csv`: 전국 주민등록인구 및 선거인수 요약
- `data/admin_dong_population_reference.csv`: KOSIS에서 추출한 2015.10, 2019.01, 2023.01 읍면동별 총인구

## 중요
선거구별 공식 인구 원자료와 선거구 경계의 완전한 결합표는 아직 확보되지 않았습니다. 따라서 지도·Top 10·인접 비교·분포는 **비교용 시각화 값**이며 실제 관측값이나 공식 순위로 인용하면 안 됩니다. 전국 총계와 최대·최소·평균 요약은 별도 표기된 자료 기준입니다.


## 6번 차트: 가상 선거구 획정 시뮬레이션
- 제22대 인접 선거구 인구 차이 지도를 선택 지도에 재사용합니다.
- 지도 클릭 또는 선거구명 목록으로 A(지역을 내보낼 선거구), B(편입할 선거구)를 선택할 수 있습니다.
- 실제 읍·면·동 이동을 실행하려면 `simulation_dong_constituency_mapping.csv`가 필요합니다.
- 연결표는 `data/simulation_dong_constituency_mapping_template.csv`를 내려받아 각 읍·면·동의 제22대 선거구코드(SGG_Code)를 입력한 뒤 앱에서 업로드합니다.
- 연결표가 없는 상태에서는 지역 소속을 추측해 인구를 이동시키지 않습니다.
- 이동 인구는 포함된 최신 읍·면·동 주민등록인구(2023년 1월 기준)를 사용합니다. 선거구 기준 인구는 기존 앱의 모형 추정값이므로 시뮬레이션 결과는 가상 시나리오입니다.

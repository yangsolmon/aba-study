# ABA 학습 (비밀번호 잠금 학습 앱)

『ABA 모듈 테스트』 원저 1,000문항, 주제별 핵심 정리, 응용모의고사 1,000문항, 랜덤조합 그림해설 10세트, 문제 풀이 전략 가이드를 한 앱에서 공부하는 PWA입니다. 모든 내용은 비밀번호로 암호화되어 있습니다.

- `docs/` — 앱(공개해도 되는 부분): 잠금 화면, 암호문 `core.json`, 암호화된 그림 `fig/*.bin`
- `tools/export.py` — 원본 데이터를 `../aba-study-private/`(평문, 로컬 전용)로 내보냄
- `tools/serve_build.py` + `tools/build.html` — 브라우저에서 비밀번호를 정해 암호화 (http://127.0.0.1:8803/build)

## 내용 갱신
1. `python -I tools/export.py <scratchpad> <원본 PDF> ../aba-study-private`
2. `python -I tools/serve_build.py` → http://127.0.0.1:8803/build 에서 비밀번호 입력
3. http://127.0.0.1:8803/docs/ 에서 확인

암호화: PBKDF2-SHA256 600,000회 → AES-256-GCM. 비밀번호는 브라우저 밖으로 나가지 않으며, 평문(`aba-study-private`)은 절대 공개 저장소에 넣지 않습니다.

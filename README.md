# 업비트 거래량 분석

사이트: https://juntae245.github.io

- 매시간 GitHub Actions 가 업비트 공개 시세를 받아 후보 점수·채점·AI 관심 종목·차트 자료·비트코인 선물(OKX)·업비트 공지를 계산해 GitHub Pages 로 올립니다. 비용 없음.
- 현재 가격과 실시간 순위는 페이지가 업비트에서 바로 받아요.
- 바로 다시 계산하려면: 저장소 → Actions → "매시간 데이터 갱신" → Run workflow.
- 저장소는 매시간 커밋 하나로 통째로 바뀝니다 (데이터가 쌓여 용량이 커지지 않게). 코드를 고칠 땐 최신 main 을 받아서 고치세요.
- 화면: `site/upbit-volume.html` · 데이터 만들기: `site/build_site.py` · 기록: `site/*.json`
- 투자 권유가 아닙니다.

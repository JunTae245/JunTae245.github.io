"""매달 모델 다시 배우기 (12/23 점검 때 추가). 시장이 바뀌니 최신 데이터까지 넣어 두 모델을 새로 학습.
1) collect_history.py 로 업비트 전체 일봉(상장일~어제) 받기
2) 최근 12개월을 처음 보는 기간으로 두고 시험 → 예전보다 나빠지지 않았을 때만 교체
   - 급등 모델(upmodel20.pkl): 상위 15개 +20% 급등 비율이 전체의 2배 이상
   - 오를 성향 모델(upmodel.pkl): 상위 15개 다음 날 오른 비율이 전체보다 높음
3) 통과하면 전체 기간으로 다시 학습해 저장, 결과를 site/retrain_log.json 에 남김"""
import json, os, pickle, subprocess, sys, time
import numpy as np, pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import upmodel as U

CSV = "/tmp/upbit_days.csv.gz"
P20 = dict(max_iter=400, learning_rate=.05, max_leaf_nodes=31, min_samples_leaf=300, random_state=0)
PUP = dict(max_iter=300, learning_rate=.05, max_leaf_nodes=31, min_samples_leaf=300, random_state=0)


def top(df, col, k=15):
    return df[df.groupby("date")[col].rank(ascending=False, method="first") <= k]


def main():
    if not os.path.exists(CSV):
        subprocess.run([sys.executable, os.path.join(HERE, "collect_history.py"), CSV], check=True)
    d = pd.read_csv(CSV, parse_dates=["date"])
    cut = d.date.max() - pd.Timedelta(days=365)
    stable = list(U.STABLE)
    x = U.frame(d)
    x["age"] = x.groupby("market").cumcount()
    g = x.groupby("market")
    ok = (g.date.shift(-1) - x.date).dt.days == 1
    x["hi1"] = (g.high.shift(-1) / x.close - 1).where(ok)
    x["lo1"] = (g.low.shift(-1) / x.close - 1).where(ok)
    x["fwd1"] = (g.close.shift(-1) / g.open.shift(-1) - 1).where(ok)
    x["dayhi"] = x.high / g.close.shift(1) - 1
    base = x[x.value >= 1e8]
    x["mkt_surge"] = x.date.map(base.groupby("date").dayhi.apply(lambda s: (s >= .2).mean()))
    x["mkt_chg"] = x.date.map(base.groupby("date").chg1.median())
    b = x[x.market == "KRW-BTC"].set_index("date").close
    x["btc7"] = x.date.map(b / b.shift(7) - 1)
    x["btc_ma50"] = x.date.map(b / b.rolling(50).mean() - 1)
    log = {"at": time.strftime("%Y-%m-%d %H:%M"), "rows": len(d), "until": str(d.date.max().date()), "test_from": str(cut.date())}

    # 급등 모델
    a = x[(x.value >= 1e8) & (x.age >= 30) & x.hi1.notna() & ~x.market.isin(stable)].copy()
    a = U.add_rel(a)
    FX = U.FR + ["mkt_surge", "mkt_chg", "btc7", "btc_ma50"]
    a["y"] = (a.hi1 >= .2).astype(int)
    tr, te = a[a.date < cut], a[a.date >= cut].copy()
    te["p"] = HistGradientBoostingClassifier(**P20).fit(tr[FX], tr.y).predict_proba(te[FX])[:, 1]
    t = top(te, "p")
    s20 = {"top": round(t.y.mean(), 4), "all": round(te.y.mean(), 4), "dn": round((t.lo1 <= -.15).mean(), 4)}
    s20["ok"] = bool(s20["top"] >= 2 * s20["all"])
    if s20["ok"]:
        full = HistGradientBoostingClassifier(**P20).fit(a[FX], a.y)
        pickle.dump({"m": full, "FX": FX}, open(os.path.join(HERE, "upmodel20.pkl"), "wb"))
    log["surge"] = s20

    # 오를 성향 모델
    u = x[(x.value >= 5e8) & (x.age >= 60) & x.fwd1.notna() & x.hi30.notna() & ~x.market.isin(stable)].copy()
    u = U.add_rel(u)
    u["yr"] = (u.fwd1 > u.groupby("date").fwd1.transform("median")).astype(int)
    u["y"] = (u.fwd1 > .002).astype(int)
    tr, te = u[u.date < cut], u[u.date >= cut].copy()
    te["g"] = HistGradientBoostingClassifier(**PUP).fit(tr[U.FR], tr.yr).predict_proba(te[U.FR])[:, 1]
    t = top(te, "g")
    sup = {"top": round(t.y.mean(), 4), "all": round(te.y.mean(), 4)}
    sup["ok"] = bool(sup["top"] > sup["all"])
    if sup["ok"]:
        full = HistGradientBoostingClassifier(**PUP).fit(u[U.FR], u.yr)
        pickle.dump(full, open(os.path.join(HERE, "upmodel.pkl"), "wb"))
    log["rise"] = sup
    p = os.path.join(HERE, "retrain_log.json")
    try:
        hist = json.load(open(p, encoding="utf-8"))
    except Exception:
        hist = []
    hist.append(log)
    json.dump(hist[-24:], open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(log, ensure_ascii=False))


if __name__ == "__main__":
    main()

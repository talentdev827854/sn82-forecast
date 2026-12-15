import pandas as pd, numpy as np
pd.set_option("display.width", 250)
d = pd.read_parquet("research/panel19.parquet"); A = 9652101
d["day"] = (d.S - A) // 7200
L = lambda x: np.log(x + 100)
d["e_tail"] = (L(d["tail"]) - L(d.truth)).abs(); d["e_carry"] = (L(d.origin) - L(d.truth)).abs(); d["e_c2"] = (L(d.carry2) - L(d.truth)).abs()
d["bias"] = L(d.truth) - L(d["tail"]); d["dp"] = np.log(d.spotT / d.spot)
sc = d[d.group.isin(["large", "mid", "near"])].copy()
# per round score for the model and carry
def score(df, col):
    g = df.groupby(["off", "S", "group"])[col].mean().unstack(); return g.mean(axis=1)
r = pd.DataFrame({"tail": score(sc, "e_tail"), "carry": score(sc, "e_carry")}).reset_index(); r["day"] = (r.S - A) // 7200
print("rounds by origin day, model err / carry err (off 0):"); print(r[r.off == 0].groupby("day")[["tail", "carry"]].mean().round(4).T)
sc["ageb"] = pd.cut(sc.age, [-1, 3, 7, 14, 30, 60, 1e4])
print("\nscored rows by age bucket:")
print(sc.groupby("ageb", observed=True).agg(n=("net", "size"), nets=("net", "nunique"), e_tail=("e_tail", "mean"), e_carry=("e_carry", "mean"), bias=("bias", "mean"), bias_med=("bias", "median"), dp_med=("dp", "median"), dp_mean=("dp", "mean")).round(3))
print("\nby age bucket x group:")
print(sc.groupby(["ageb", "group"], observed=True).agg(n=("net", "size"), nets=("net", "nunique"), e_tail=("e_tail", "mean"), e_carry=("e_carry", "mean"), bias_med=("bias", "median"), dp_med=("dp", "median")).round(3))
# all subnets (incl. tail): price drift by age, relative to cross-section median per round
a = d[d.in_sim & d.dp.notna()].copy(); a["rel"] = a.dp - a.groupby(["off", "S"]).dp.transform("median"); a["ageb"] = pd.cut(a.age, [-1, 3, 7, 14, 30, 60, 1e4])
print("\nall subnets: 7d log price move relative to round median, by age:")
print(a.groupby("ageb", observed=True).agg(n=("net", "size"), nets=("net", "nunique"), med=("rel", "median"), mean=("rel", "mean"), q25=("rel", lambda x: x.quantile(.25)), q75=("rel", lambda x: x.quantile(.75))).round(3))
print("\nshare of total model error from scored rows with age<14:", round(sc[sc.age < 14].e_tail.sum() / sc.e_tail.sum(), 3), "rows share", round((sc.age < 14).mean(), 3))

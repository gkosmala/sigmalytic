from backend.gamma.spot_levels import bs_gamma, bs_price, implied_vol, spot_levels


def _opt(k, typ, oi, iv=None, gamma=None, bid=None, ask=None, dte=20):
    return {"strike": k, "option_type": typ, "open_interest": oi, "volume": 0, "dte": dte,
            "implied_volatility": iv, "gamma": gamma, "bid": bid, "ask": ask}


def test_implied_vol_round_trip():
    p = bs_price(True, 100, 105, 30 / 365, 0.3)
    assert abs(implied_vol(True, p, 100, 105, 30 / 365) - 0.3) < 1e-3


def test_walls_bracket_price_and_far_strikes_ignored():
    chain = [_opt(240, "put", 90000, iv=0.3), _opt(310, "put", 5000, iv=0.3), _opt(300, "put", 3000, iv=0.3),
             _opt(320, "call", 6000, iv=0.3), _opt(330, "call", 2000, iv=0.3), _opt(310, "call", 9000, iv=0.3)]
    out = spot_levels(chain, 315.16)
    assert out["call_wall"] == 320          # 310 calls are below price
    assert out["put_wall"] == 310           # 240 is outside the 20% window
    assert out["gamma_flip"] is not None and 268 < out["gamma_flip"] < 363


def test_iv_solved_from_quotes_when_feed_has_no_greeks():
    t = 20 / 365
    cp = bs_price(True, 100, 105, t, 0.25)
    pp = bs_price(False, 100, 95, t, 0.25)
    chain = [_opt(105, "call", 1000, bid=cp * 0.98, ask=cp * 1.02),
             _opt(95, "put", 3000, bid=pp * 0.98, ask=pp * 1.02)]
    out = spot_levels(chain, 100)
    assert out["call_wall"] == 105 and out["put_wall"] == 95
    assert out["gamma_sources"]["solved IV"] == 2
    assert out["gamma_flip"] is not None and 95 < out["gamma_flip"] < 105


def test_no_data_is_reported_not_invented():
    out = spot_levels([], 100)
    assert out["call_wall"] is None and out["put_wall"] is None and out["gamma_flip"] is None
    assert out["notes"]

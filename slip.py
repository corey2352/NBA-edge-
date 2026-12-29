import base64
import json
import unicodedata
import requests
import streamlit as st
from core import STATS, check_leg
from data_edge import _all_player_logs, _normalize_log, _season_label, _date_sort_key, ProviderError

PROMPT = """Read this betting slip. Return only a JSON array, one object per NBA player leg:
{\"player\": full name, \"stat\": one of PTS REB AST PRA PR PA RA, \"line\": number, \"side\": \"over\" or \"under\"}
More/higher means over, less/lower means under. Skip other stats and anything unreadable. Never guess."""


def read_slip(image):
    r = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers={"x-api-key": st.secrets["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"},
        json={"model": "claude-sonnet-5-6", "max_tokens": 4000, "messages": [{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": image.type,
                                             "data": base64.b64encode(image.getvalue()).decode()}},
            {"type": "text", "text": PROMPT}]}]}, timeout=60)
    r.raise_for_status()
    text = "".join(b.get("text", "") for b in r.json()["content"])
    return json.loads(text[text.index("["): text.rindex("]") + 1])


def plain(name):
    text = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode()
    return " ".join(text.lower().replace(".", "").split())


@st.cache_data(ttl=21600)
def game_logs(name, season):
    """Find a player's NBA.com game logs by exact normalized name."""
    wanted = plain(name)
    raw = _all_player_logs(_season_label(season))
    ids = {int(row.get("PLAYER_ID") or 0) for row in raw if plain(row.get("PLAYER_NAME") or "") == wanted}
    if len(ids) != 1:
        return None
    pid = next(iter(ids))
    rows = [_normalize_log(row) for row in raw if int(row.get("PLAYER_ID") or 0) == pid]
    rows.sort(key=lambda g: _date_sort_key(g["game"]["date"]), reverse=True)
    return rows


def render(today):
    st.title("Slip checker")
    image = None
    if "ANTHROPIC_API_KEY" in st.secrets:
        image = st.file_uploader("Upload a slip screenshot", type=["png", "jpg", "jpeg"], key="slip_image_upload")
    try:
        if image and st.session_state.get("slip_id") != image.file_id:
            with st.spinner("Reading your slip"):
                st.session_state.legs = read_slip(image)
                st.session_state.slip_id = image.file_id
        if "legs" not in st.session_state:
            st.session_state.legs = [{"player": "", "stat": "PTS", "line": 0.0, "side": "over"}]
        st.caption("Type or fix your picks (stat: PTS, REB, AST, PRA, PR, PA, RA), then check.")
        legs = st.data_editor(st.session_state.legs, hide_index=True, num_rows="dynamic", key="slip_legs_editor")
        if not st.button("Check slip", type="primary", key="slip_check_button"):
            return
        season = today.year if today.month >= 10 else today.year - 1
        results = []
        for leg in legs:
            if not leg.get("player"): continue
            stat, side = str(leg["stat"]).upper(), str(leg["side"]).lower()
            if stat not in STATS or side not in ("over", "under"):
                st.warning(f"Skipped {leg['player']}: check the stat and side."); continue
            logs = game_logs(leg["player"], season)
            results.append((leg, stat, side, check_leg(logs or [], stat, float(leg["line"]), side)))
    except (requests.RequestException, ProviderError, ValueError, TypeError, IndexError, KeyError):
        st.error("Couldn't finish the check. NBA.com data may be temporarily unavailable, or the player name may not match.")
        return
    for leg, stat, side, (projection, chance, color, n) in sorted(results, key=lambda r: -(r[3][1] or 0)):
        with st.container(border=True):
            st.subheader(f"{leg['player']}: {side} {leg['line']} {stat}")
            if chance is None: st.write(f"No rating: player not matched or under 10 games ({n}).")
            else:
                st.markdown(f"## :{color}[{chance}%]")
                st.write(f"Projected {projection} {stat}, from {n} games this season")
    st.caption("Uses historical NBA.com box scores only. These estimates are not calibrated and do not account for all injuries or matchup effects.")

"""HTML for the card design. Photos and logos come from ESPN's image server."""
from html import escape

ESPN = "https://a.espncdn.com/i"
CODES = {"GSW": "gs", "NYK": "ny", "NOP": "no", "SAS": "sa", "UTA": "utah", "WAS": "wsh"}
GREEN, BLUE, RED, AMBER = "#22c55e", "#3b82f6", "#ef4444", "#f5b301"
PANEL = "background:#111a2e;border:1px solid #27406b;border-radius:14px;padding:12px;margin:8px 0;color:#f8fafc"


def logo(abbr, size=44):
    if not abbr:
        return ""
    code = CODES.get(abbr, abbr.lower())
    return f'<img src="{ESPN}/teamlogos/nba/500/{code}.png" width="{size}" height="{size}">'


def photo(player_id, size=52):
    return (f'<img src="{ESPN}/headshots/nba/players/full/{int(player_id)}.png" width="{size}" height="{size}" '
            'style="object-fit:cover;border-radius:50%;background:#1e293b">')


def box(body):
    return f'<div style="{PANEL}">{body}</div>'


def game(away, home, time, spread, total, away_points, home_points):
    """away/home are abbreviations."""
    def side(abbr, points):
        implied = "—" if points is None else f"{points:.1f} implied"
        return f'<div style="text-align:center">{logo(abbr)}<div><b>{escape(str(abbr))}</b></div><small>{implied}</small></div>'
    line = "Lines unavailable"
    if spread is not None and total is not None:
        line = f"{escape(str(home))} {spread:+.1f} &nbsp;|&nbsp; O/U {total:g}"
    return box('<div style="display:grid;grid-template-columns:1fr 2fr 1fr;align-items:center">'
               f'{side(away, away_points)}<div style="text-align:center"><b>{escape(time)}</b><div>{line}</div></div>'
               f'{side(home, home_points)}</div>')


def analysis(spread, columns, insight):
    """columns: (title, percent, names, color)."""
    size = abs(spread or 0)
    text, color = (("Competitive game", GREEN) if size < 6 else
                   ("Moderate blowout risk", AMBER) if size < 11 else ("High blowout risk", RED))
    cells = "".join(f'<div style="border-left:3px solid {c};padding-left:6px"><small>Favors</small><br><b>{t}</b><br>'
                    f'<span style="color:{c}">({p}%)</span><br><small>{escape(n)}</small></div>'
                    for t, p, n, c in columns)
    return box(f'<div style="text-align:center"><span style="background:{color};color:#06120a;border-radius:12px;padding:3px 12px">'
               f'<b>{text}</b></span></div><p style="margin:8px 0 4px"><b>Game analysis</b></p>'
               f'<div style="display:grid;grid-template-columns:repeat(3,1fr);gap:6px">{cells}</div>'
               f'<p style="margin:10px 0 0">💡 <span style="color:{AMBER}">Key insight:</span> {escape(insight)}</p>')


def logo_url(abbr):
    return f"{ESPN}/teamlogos/nba/500/{CODES.get(abbr, str(abbr).lower())}.png" if abbr else None


def name_line(player_id, name, abbr):
    return (f'<div style="display:flex;gap:8px;align-items:center">{photo(player_id, 40)}'
            f'<b>{escape(name)}</b>{logo(abbr, 26)}</div>')


def player_row(player_id, name, position, stats, abbr=None):
    cells = "".join(f'<div style="text-align:center"><small>{k}</small><br><b>{v}</b></div>' for k, v in stats.items())
    return box('<div style="display:flex;gap:10px;align-items:center">'
               f'{photo(player_id)}<div><b>{escape(name)}</b> {logo(abbr, 24)}<br><small>{escape(position)}</small></div></div>'
               f'<div style="display:grid;grid-template-columns:repeat({len(stats)},1fr);margin-top:6px">{cells}</div>')


def player_header(player_id, name, team, abbr, position, status, matchup):
    color = RED if "out" in status or status == "not playing" else GREEN
    return box('<div style="display:flex;gap:10px;align-items:center">'
               f'{photo(player_id, 84)}<div style="flex:1"><b style="font-size:1.25rem">{escape(name)}</b><br>'
               f'{escape(team)} • {escape(position)}<br><span style="color:{color}"><b>{escape(status.title())}</b></span><br>'
               f'<small>{escape(matchup)}</small></div>{logo(abbr, 48)}</div>')


def stat_tiles(items):
    """items: (label, projection, difference from season average)."""
    cells = "".join(f'<div style="{PANEL};margin:0;padding:8px 2px;text-align:center"><small>{k}</small><br>'
                    f'<b style="font-size:1.3rem">{v:.1f}</b><br><span style="color:{GREEN if d >= 0 else RED}">({d:+.1f})</span></div>'
                    for k, v, d in items)
    return f'<div style="display:grid;grid-template-columns:repeat({len(items)},1fr);gap:6px">{cells}</div>'


def table(title, head, rows, highlight_first=False):
    th = "".join(f'<th style="text-align:right;border:0;padding:4px">{escape(h)}</th>' for h in head)
    body = ""
    for i, row in enumerate(rows):
        shade = "background:#0b4a9e" if highlight_first and i == 0 else ""
        tds = "".join(f'<td style="text-align:{"left" if j == 0 else "right"};border:0;padding:4px">{escape(str(v))}</td>'
                      for j, v in enumerate(row))
        body += f'<tr style="{shade}">{tds}</tr>'
    return box(f'<b>{escape(title)}</b><table style="width:100%;font-size:.85rem;margin-top:6px"><tr>{th}</tr>{body}</table>')


def photo_url(player_id):
    return f"{ESPN}/headshots/nba/players/full/{int(player_id)}.png"

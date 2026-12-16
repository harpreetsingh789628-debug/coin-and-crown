"""Collect recent scam headlines and India search trends into trends.md (no API keys)."""
import datetime, urllib.request, urllib.parse, xml.etree.ElementTree as ET

def items(url, n):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return ET.fromstring(r.read()).findall('.//item')[:n]

out = [f'# Trends, {datetime.date.today()}', '', 'Headlines are leads only. Check facts before making a video.']
feeds = [(f'Scam news: {q}', 'https://news.google.com/rss/search?' + urllib.parse.urlencode(
            {'q': q + ' when:7d', 'hl': 'en-IN', 'gl': 'IN', 'ceid': 'IN:en'}), 10)
         for q in ('online scam India', 'UPI fraud', 'cyber crime new scam')]
feeds.append(('Google Trends India (all topics)', 'https://trends.google.com/trending/rss?geo=IN', 20))
ok = 0
for title, url, n in feeds:
    out += ['', f'## {title}']
    try:
        found = items(url, n)
        out += [f"- [{i.findtext('title')}]({i.findtext('link')})" for i in found]
        ok += bool(found)
    except Exception as e:
        out.append(f'Could not fetch: {e}')
if not ok:
    raise SystemExit('no feed returned anything')
open('trends.md', 'w', encoding='utf-8').write('\n'.join(out) + '\n')

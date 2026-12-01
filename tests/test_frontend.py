"""Checks that the static frontend matches its own markup and the API.

Most read the page as text. ``formatDate`` and the sync button are executed if
Node.js is installed. Layout is only checked through the CSS that keeps it right.
"""

import json
import re
import shutil
import subprocess

import pytest

from main import StationResponse, app
from tests.helpers import PROJECT_ROOT


@pytest.fixture(scope='module')
def html():
    """The frontend page's source."""
    return (PROJECT_ROOT / 'static' / 'index.html').read_text(encoding='utf-8')


def test_page_is_served_at_root(client):
    """``/`` returns the frontend."""
    response = client.get('/')
    assert response.status_code == 200
    assert response.headers['content-type'].startswith('text/html')
    assert '<title>RapidPassNOW</title>' in response.text


def test_script_only_uses_existing_elements(html):
    """Every element the script looks up is in the markup."""
    used = set(re.findall(r"getElementById\('([^']+)'\)", html))
    defined = set(re.findall(r'\bid="([^"]+)"', html))
    assert used and used <= defined


def test_script_only_calls_existing_endpoints(html):
    """Every path the script fetches is an API endpoint."""
    used = set(re.findall(r"fetch\([`'](/\w+)", html))
    assert used == {'/nearest', '/sync'}
    assert used <= set(app.openapi()['paths'])


def test_script_only_reads_existing_station_fields(html):
    """Every station field the script shows is in the API response."""
    used = set(re.findall(r'\bstation\.(\w+)', html))
    assert used and used <= set(StationResponse.model_fields)


def test_page_is_mobile_friendly(html):
    """The page sets a viewport so it scales on phones."""
    assert 'name="viewport"' in html


def test_page_shows_station_date(html):
    """The result shows which day the station is open."""
    assert 'station.date' in html


@pytest.mark.skipif(not shutil.which('node'), reason='Node.js is not installed')
@pytest.mark.parametrize('timezone', ['America/New_York', 'Asia/Tokyo', 'Pacific/Honolulu'])
@pytest.mark.parametrize('date, now, expected', [
    ('2026-12-01', '2026-12-01T15:00:00Z', 'Today (Tue, Dec 1, 2026)'),
    ('2026-12-02', '2026-12-01T15:00:00Z', 'Tomorrow (Wed, Dec 2, 2026)'),
    ('2026-12-21', '2026-12-01T15:00:00Z', 'Mon, Dec 21, 2026'),
    # 10 PM on Nov 30 in Virginia, though already Dec 1 in UTC
    ('2026-12-01', '2026-12-01T03:00:00Z', 'Tomorrow (Tue, Dec 1, 2026)'),
    ('2027-01-01', '2026-12-31T15:00:00Z', 'Tomorrow (Fri, Jan 1, 2027)'),
])
def test_format_date(html, monkeypatch, timezone, date, now, expected):
    """Dates are right, and relative to Virginia, in any visitor timezone."""
    monkeypatch.setenv('TZ', timezone)
    function = re.search(r'function formatDate.*?\n    }\n', html, re.DOTALL).group()
    code = f'{function}; console.log(formatDate({json.dumps(date)}, new Date({json.dumps(now)})))'
    result = subprocess.run(['node', '-e', code], capture_output=True, text=True, check=True)
    assert result.stdout.strip() == expected


def test_card_padding_is_included_in_its_width(html):
    """Without this the card is wider than a phone's screen."""
    assert '* { box-sizing: border-box; }' in html


def test_drive_link_is_readable(html):
    """The link sets its own text color; links are blue by default."""
    rule = re.search(r'\.drive-btn \{(.*?)\}', html, re.DOTALL).group(1)
    assert re.search(r'(?<!-)color: white', rule)


def click_sync(html, fetch):
    """Run the page's script with a stub DOM and the given fetch, then click sync.

    Returns:
        The message element's text and class, and the button's final state.
    """
    script = re.search(r'<script>(.*?)</script>', html, re.DOTALL).group(1)
    code = f'''
        const elements = {{}};
        globalThis.document = {{ getElementById: id => elements[id] ??= {{
            style: {{}}, addEventListener(type, handler) {{ this[type] = handler; }} }} }};
        globalThis.fetch = {fetch};
        {script}
        elements['sync-btn'].click().then(() => console.log(JSON.stringify({{
            text: syncMsg.textContent, class: syncMsg.className,
            disabled: syncBtn.disabled, button: syncBtn.textContent }})));
    '''
    result = subprocess.run(
        ['node'], input=code, capture_output=True, text=True, encoding='utf-8', check=True
    )
    return json.loads(result.stdout)


@pytest.mark.skipif(not shutil.which('node'), reason='Node.js is not installed')
@pytest.mark.parametrize('fetch, text, css_class', [
    ("async (url, options) => ({ok: url === '/sync' && options.method === 'POST'})",
     'Sync requested. Updated stations will appear once it finishes.', ''),
    ("async () => ({ok: false, json: async () => ({detail: 'not now.'})})",
     'Sync failed: not now.', 'error'),
    # An error page that isn't JSON
    ("async () => ({ok: false, json: async () => JSON.parse('<html>')})",
     'Sync failed: please try again later.', 'error'),
    ("async () => { throw new TypeError('Failed to fetch') }",
     'Sync failed: could not reach the server.', 'error'),
])
def test_sync_message(html, fetch, text, css_class):
    """The message matches what happened, and the button is usable again."""
    assert click_sync(html, fetch) == {
        'text': text, 'class': css_class, 'disabled': False, 'button': 'Sync Data (Admin)',
    }

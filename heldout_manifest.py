"""Private pointer-only benchmark preparation. Does not run similarity searches."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import html
import json
import os
from pathlib import Path
import re
import time
import urllib.parse
import urllib.request

from documents import extract_document

ROOT = Path(__file__).parent
PRIVATE = ROOT / 'evaluation' / 'private'
ALLOWED = {'cc-by', 'cc-by-4.0', 'cc-by-sa', 'cc-by-sa-4.0', 'cc0', 'public-domain', 'cc by', 'cc by-sa'}
ENGLISH = ['Aerodynamics', 'Thermodynamics', 'Fluid mechanics', 'Heat transfer', 'Entropy',
           'Reynolds number', 'Bernoulli principle', 'Solar cell', 'Wind turbine', 'Semiconductor',
           'Fourier transform', 'Laplace transform', 'Control theory', 'Signal processing',
           'Finite element method', 'Computational fluid dynamics', 'Internal combustion engine',
           'Electric motor', 'Magnetic field', 'Electromagnetic induction', 'Optical fiber', 'Laser']
HINDI = ['भारतीय अंतरिक्ष अनुसंधान संगठन', 'चन्द्रयान-३', 'मंगलयान', 'सौर ऊर्जा', 'पवन ऊर्जा',
         'जल विद्युत', 'विद्युत मोटर', 'अर्धचालक', 'प्रकाशीय तन्तु', 'नाभिकीय ऊर्जा', 'भारतीय रेल',
         'भारतीय प्रौद्योगिकी संस्थान', 'भारतीय विज्ञान संस्थान', 'आर्यभट', 'सी वी रमन',
         'सत्येन्द्र नाथ बोस', 'मेघनाद साहा', 'होमी जहाँगीर भाभा', 'विक्रम साराभाई',
         'जगदीश चन्द्र बसु', 'श्रीनिवास रामानुजन', 'राष्ट्रीय प्रौद्योगिकी संस्थान',
         'ब्रह्मगुप्त', 'भास्कराचार्य', 'संचार उपग्रह', 'दूरसंचार', 'कंप्यूटर विज्ञान', 'रोबोट',
         'सूचना प्रौद्योगिकी', 'जैव प्रौद्योगिकी', 'ध्वनि', 'विद्युत धारा']


def digest(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def api_url(host, path, params):
    return 'https://' + host + path + '?' + urllib.parse.urlencode(params)


def get_json(url):
    # Only fixed official metadata API hosts; no repository scraping or redirects.
    host = urllib.parse.urlsplit(url).hostname
    if host not in {'en.wikipedia.org', 'hi.wikipedia.org', 'api.openalex.org', 'www.ebi.ac.uk'}:
        raise ValueError('Unsupported benchmark metadata host.')
    if host == 'api.openalex.org' and os.environ.get('OPENALEX_API_KEY'):
        url += '&api_key=' + urllib.parse.quote(os.environ['OPENALEX_API_KEY'])
    request = urllib.request.Request(url, headers={'User-Agent': os.environ.get('SOURCEWISE_USER_AGENT', 'SourcewiseBenchmark/1.0 (private source evaluation)'), 'Accept': 'application/json'})
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    with urllib.request.build_opener(NoRedirect).open(request, timeout=20) as response:
        body = response.read(8 * 1024 * 1024 + 1)
    if len(body) > 8 * 1024 * 1024:
        raise ValueError('Benchmark metadata response exceeded limit.')
    time.sleep(.4)
    return json.loads(body)


def abstract_text(value):
    return html.unescape(re.sub(r'<[^>]+>', ' ', value or '')).strip()


def inverted_text(item):
    positions = {i: word for word, indices in (item.get('abstract_inverted_index') or {}).items() for i in indices}
    return ' '.join(positions[i] for i in sorted(positions))


def pointer_case(identifier, family, url, title, license_value, license_evidence, retriever, body, language='en'):
    document = extract_document('source.txt', body.encode('utf-8'))
    if len(document.tokens) < 16:
        raise ValueError('Source passage too short.')
    start = document.tokens[0].start
    end = document.tokens[min(20, len(document.tokens)) - 1].end
    return {'id': identifier, 'split': 'held_out', 'family': family, 'language': language,
            'label': 'copied', 'source_url': url, 'title': title, 'license': license_value,
            'license_evidence': license_evidence, 'license_status': 'metadata_asserted_allowed',
            'retrieved_at': datetime.now(timezone.utc).isoformat(), 'retriever': retriever,
            'evidence_scope': 'intro_extract' if family.startswith(('wikipedia', 'hindi')) else 'abstract',
            'source_body_sha256': digest(body), 'passage_start': start, 'passage_end': end,
            'passage_sha256': digest(body[start:end]), 'target_recipe': 'copied_slice', 'ready': True}


def wikipedia(language, titles, wanted):
    cases = []
    for offset in range(0, len(titles), 8):
        params = {'action': 'query', 'format': 'json', 'prop': 'extracts|info', 'explaintext': 1,
                  'exintro': 1, 'inprop': 'url', 'exlimit': 'max', 'redirects': 1,
                  'titles': '|'.join(titles[offset:offset + 8]), 'meta': 'siteinfo', 'siprop': 'rightsinfo'}
        metadata = get_json(api_url(language + '.wikipedia.org', '/w/api.php', params))
        rights = metadata.get('query', {}).get('rightsinfo', {})
        if '/licenses/by-sa/' not in rights.get('url', ''):
            raise ValueError('Wikipedia license metadata could not be verified.')
        for page in metadata.get('query', {}).get('pages', {}).values():
            if 'missing' in page:
                continue
            body = page.get('extract', '')
            retriever = {'kind': 'wikipedia_intro', 'language': language, 'pageid': page['pageid']}
            try:
                case = pointer_case(f'wiki-{language}-{page["pageid"]}', 'hindi_wikipedia' if language == 'hi' else 'wikipedia_en',
                                    page.get('fullurl'), page.get('title'), rights['text'],
                                    {'field': 'query.rightsinfo', 'value': rights, 'pageid': page['pageid']}, retriever, body, language)
            except ValueError:
                continue
            cases.append(case)
            if len(cases) == wanted:
                return cases
    return cases


def papers(wanted=18):
    params = {'query': 'OPEN_ACCESS:Y AND LICENSE:"cc by"', 'format': 'json', 'pageSize': 60, 'resultType': 'core'}
    url = api_url('www.ebi.ac.uk', '/europepmc/webservices/rest/search', params)
    data = get_json(url)
    cases = []
    for item in data.get('resultList', {}).get('result', []):
        if item.get('license', '').lower() not in ALLOWED or not item.get('pmcid'):
            continue
        body = abstract_text(item.get('abstractText'))
        retriever = {'kind': 'europepmc_abstract', 'id': item['id'], 'source': item['source']}
        try:
            case = pointer_case('pmc-' + item['pmcid'], 'open_paper', 'https://pmc.ncbi.nlm.nih.gov/articles/' + item['pmcid'] + '/',
                                item.get('title'), item['license'], {'metadata_url': url, 'field': 'resultList.result[].license', 'id': item['id'], 'value': item['license']}, retriever, body)
        except ValueError:
            continue
        cases.append(case)
        if len(cases) == wanted:
            break
    return cases


def reports(wanted=22):
    params = {'filter': 'type:report,primary_location.license:cc-by', 'per-page': 150,
              'select': 'id,title,type,primary_location,doi,abstract_inverted_index'}
    url = api_url('api.openalex.org', '/works', params)
    data = get_json(url)
    cases = []
    for item in data.get('results', []):
        location = item.get('primary_location') or {}
        if location.get('license') not in ALLOWED:
            continue
        try:
            case = pointer_case('report-' + item['id'].rsplit('/', 1)[-1], 'global_report_abstract',
                                item.get('doi') or location.get('landing_page_url') or item['id'], item.get('title'), location['license'],
                                {'metadata_url': item['id'].replace('https://openalex.org/', 'https://api.openalex.org/works/'), 'field': 'primary_location.license', 'value': location['license']},
                                {'kind': 'openalex_abstract', 'id': item['id'].rsplit('/', 1)[-1]}, inverted_text(item))
        except ValueError:
            continue
        cases.append(case)
        if len(cases) == wanted:
            break
    return cases


def indian_thesis_pointers(wanted=17):
    params = {'filter': 'primary_location.source.id:S4377209701,type:dissertation', 'per-page': wanted,
              'select': 'id,title,type,doi,primary_location'}
    url = api_url('api.openalex.org', '/works', params)
    data = get_json(url)
    cases = []
    for item in data.get('results', []):
        location = item.get('primary_location') or {}
        cases.append({'id': 'india-thesis-' + item['id'].rsplit('/', 1)[-1], 'split': 'held_out',
                      'family': 'indian_thesis_pointer_only', 'label': 'copied', 'title': item.get('title'),
                      'source_url': location.get('landing_page_url') or item.get('doi') or item['id'],
                      'license': location.get('license'), 'license_status': 'unverified_pointer_only',
                      'license_evidence': {'metadata_url': item['id'].replace('https://openalex.org/', 'https://api.openalex.org/works/'), 'field': 'primary_location.license', 'value': location.get('license')},
                      'retrieved_at': datetime.now(timezone.utc).isoformat(), 'ready': False,
                      'source_body_sha256': None, 'passage_start': None, 'passage_end': None,
                      'reason': 'Pointer only: no thesis text fetched, license/access/passage selection pending. Exclude from evaluation denominators.'})
    return cases


ORIGINALS = [
    'For this private evaluation I chose a new sensor arrangement and described the measurement sequence without copying a published methodology paragraph.',
    'The proposed classroom exercise asks students to compare three paper rotor shapes while recording their own observations in a locally prepared worksheet.',
    'Our example report separates calibration notes from observations and explains why an unexpected reading should be repeated before drawing an engineering conclusion.',
    'This original benchmark paragraph describes a hypothetical heat transfer demonstration whose values are intentionally unspecified because no physical experiment was conducted.',
    'इस निजी मूल्यांकन के लिए मैंने मापन की एक नई प्रक्रिया लिखी है जिसमें विद्यार्थी अपने अवलोकन स्वयं दर्ज करते हैं और निष्कर्ष से पहले उपकरण जाँचते हैं।',
    'यह मौलिक उदाहरण किसी प्रकाशित शोध से नहीं लिया गया है इसमें एक काल्पनिक कक्षा प्रयोग की योजना और परिणाम लिखने की सावधानियाँ समझाई गई हैं।',
    'हमारे उदाहरण में ऊर्जा की तुलना करने से पहले समय और तापमान के अभिलेख अलग रखे जाते हैं ताकि विद्यार्थी अपनी गणना की सीमाएँ पहचान सकें।',
    'इस परीक्षण अनुच्छेद में वास्तविक प्रयोग के आँकड़े प्रस्तुत नहीं किए गए हैं इसका उद्देश्य केवल दस्तावेज तुलना की प्रक्रिया का स्वतंत्र मूल्यांकन करना है।',
]


def freeze():
    destination = PRIVATE / 'manifest.json'
    if destination.exists():
        raise SystemExit('A frozen manifest already exists. Do not overwrite or retune it.')
    en = wikipedia('en', ENGLISH, 22)
    hi = wikipedia('hi', HINDI, 22)
    oa = papers()
    global_reports = reports()
    pointers = indian_thesis_pointers()
    cases = en + hi + oa + global_reports + pointers
    for i, body in enumerate(ORIGINALS):
        cases.append({'id': f'original-heldout-{i}', 'split': 'held_out', 'family': 'original_control',
                      'language': 'hi' if i >= 4 else 'en', 'label': 'original', 'ready': True,
                      'target_recipe': 'authored_original', 'original_text': body,
                      'license': 'CC0-1.0 (newly authored evaluation text)',
                      'text_sha256': digest(body), 'note': 'New synthetic original; uniqueness across the entire web is not proven.'})
    for i, base in enumerate(en[:4] + hi[:4]):
        cases.append({'id': f'quoted-heldout-{i}', 'split': 'held_out', 'family': 'quoted_control',
                      'language': base['language'], 'label': 'quoted_and_cited', 'ready': True,
                      'target_recipe': 'quote_and_cite', 'base_case': base['id'],
                      'exclude_quotes': True, 'exclude_bibliography': True,
                      'license': base['license'], 'license_evidence': base['license_evidence']})
    if len(en) < 22 or len(hi) < 22 or len(oa) < 18 or len(global_reports) < 22 or len(cases) < 117:
        raise SystemExit('Source coverage shortfall; manifest was not frozen: ' + str(dict(Counter(c['family'] for c in cases))))
    # Reject overlap with the already inspected/tuned source set.
    tuning = json.loads((ROOT / 'evaluation' / 'fixtures.json').read_text(encoding='utf-8'))
    tuning_urls = {r['source_url'].rstrip('/') for r in tuning}
    if any(c.get('source_url', '').rstrip('/') in tuning_urls for c in cases):
        raise ValueError('Held-out source overlaps the tuning set.')
    code_files = ['normalization.py', 'documents.py', 'source_windows.py', 'query_selection.py',
                  'similarity.py', 'web_sources.py', 'response_cache.py', 'live_providers.py']
    settings = {'frozen_at': datetime.now(timezone.utc).isoformat(), 'query_words': 12,
                'max_queries': 20, 'minimum_matching_words': 8, 'source_character_cap': 500000,
                'window_characters': 24000, 'max_windows': 3, 'paraphrase_detection': False,
                'code_sha256': {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in code_files}}
    payload = {'version': 1, 'private': True, 'outcomes_inspected': False, 'settings': settings,
               'composition': dict(Counter(c['family'] for c in cases)), 'cases': cases,
               'notes': ['Third-party text is not stored; metadata pointers, offsets and hashes only.',
                         'Report and paper cases currently target abstract evidence, not full-report/full-paper recall.',
                         '17 Indian thesis pointers are unverified and not ready to score. They do not contribute to accuracy denominators.',
                         'Quoted controls share source groups with copied cases; confidence intervals must account for non-independent controls.',
                         'No held-out search or matching outcome was evaluated during collection.']}
    PRIVATE.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(payload, ensure_ascii=False, indent=2)
    destination.write_text(serialized, encoding='utf-8')
    (PRIVATE / 'manifest.sha256').write_text(digest(serialized) + '\n', encoding='ascii')
    print(json.dumps({'frozen_records': len(cases), 'ready': sum(c['ready'] for c in cases), 'composition': payload['composition'], 'outcomes_evaluated': 0}))


def resolve(case):
    """Fetch at test time; hashes make source drift unavailable, never a false zero."""
    retriever = case['retriever']
    if retriever['kind'] == 'wikipedia_intro':
        url = api_url(retriever['language'] + '.wikipedia.org', '/w/api.php',
                      {'action': 'query', 'format': 'json', 'prop': 'extracts', 'pageids': retriever['pageid'], 'explaintext': 1, 'exintro': 1})
        data = get_json(url)
        body = next(iter(data['query']['pages'].values())).get('extract', '')
    elif retriever['kind'] == 'openalex_abstract':
        url = api_url('api.openalex.org', '/works/' + retriever['id'], {'select': 'abstract_inverted_index'})
        body = inverted_text(get_json(url))
    elif retriever['kind'] == 'europepmc_abstract':
        url = api_url('www.ebi.ac.uk', '/europepmc/webservices/rest/search',
                      {'query': 'EXT_ID:' + retriever['id'] + ' AND SRC:' + retriever['source'], 'format': 'json', 'pageSize': 1, 'resultType': 'core'})
        items = get_json(url).get('resultList', {}).get('result', [])
        if not items:
            raise ValueError('Source metadata unavailable.')
        body = abstract_text(items[0].get('abstractText'))
    else:
        raise ValueError('Unsupported held-out source retriever.')
    if digest(body) != case['source_body_sha256']:
        raise ValueError('Source changed since freeze; saved offsets are invalid.')
    passage = body[case['passage_start']:case['passage_end']]
    if digest(passage) != case['passage_sha256']:
        raise ValueError('Passage hash mismatch.')
    return passage


def lock_settings():
    """A separate final lock supersedes collection-time hashes without changing cases."""
    destination = PRIVATE / 'settings-final.json'
    if destination.exists():
        raise SystemExit('Final settings already locked; do not silently retune held-out evaluation.')
    serialized = (PRIVATE / 'manifest.json').read_text(encoding='utf-8')
    expected_hash = (PRIVATE / 'manifest.sha256').read_text(encoding='ascii').strip()
    if digest(serialized) != expected_hash:
        raise ValueError('Frozen cohort hash mismatch.')
    if list(PRIVATE.glob('results*.json')):
        raise ValueError('Outcome files exist; do not lock settings after inspecting evaluation.')
    files = ['normalization.py', 'documents.py', 'source_windows.py', 'query_selection.py',
             'similarity.py', 'web_sources.py', 'response_cache.py', 'live_providers.py',
             'tavily_connection.py', 'scan_runtime.py', 'heldout_manifest.py']
    payload = {'locked_at': datetime.now(timezone.utc).isoformat(), 'manifest_sha256': expected_hash,
               'supersedes': 'manifest.settings contains collection-time hashes only; this file is the final evaluation lock.',
               'outcomes_inspected': False, 'second_provider': 'deferred by user; no Brave key',
               'settings': {'normalization': 'symmetric-text-v2', 'query_words': 12, 'max_queries': 20,
                            'minimum_matching_words': 8, 'source_character_cap': 500000,
                            'window_characters': 24000, 'max_windows': 3, 'paraphrase_detection': False},
               'code_sha256': {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in files}}
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    destination.write_text(text, encoding='utf-8')
    (PRIVATE / 'settings-final.sha256').write_text(digest(text) + '\n', encoding='ascii')
    print('Final settings locked against the frozen cohort; held-out outcomes remain unopened.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['freeze', 'lock-settings'])
    args = parser.parse_args()
    freeze() if args.action == 'freeze' else lock_settings()

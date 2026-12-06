"""The trainer's tips read out by a speech server of your own, for a voice better than the browser's.

Any server that takes OpenAI's speech request works: POST <address>/audio/speech with {model, input, voice,
response_format}, answering with the sound. Many run on your own computer (Kokoro-FastAPI, openedai-speech, LocalAI);
OpenAI's own takes a key. The app sends the server the tip's text and nothing else, and hands the page the sound. Set
on the computer only (Settings › Trainer › Speech server); the key never leaves the app: the page is told only that one
is set, and backups and bug reports leave it out.

Settings, in elevendash.json: speech_url, speech_model, speech_voice, speech_voice_zh (Chinese tips; empty: the same
voice), speech_key.
"""
import ipaddress
import json
import urllib.error
import urllib.parse
import urllib.request

FIELDS = {'speech_url': 300, 'speech_model': 80, 'speech_voice': 80, 'speech_voice_zh': 80, 'speech_key': 400}
MODEL, VOICE = 'tts-1', 'alloy'         # what OpenAI's own calls them; most servers take these too
MAX_TEXT = 1000                         # a tip is a sentence or two
MAX_SOUND = 20 << 20
TIMEOUT = 30
LOCAL_ENDINGS = ('.local', '.lan', '.home', '.internal', '.home.arpa', '.localdomain', '.ts.net')


class SpeechError(Exception):
    """What went wrong, in words for the person using the app."""


def endpoint(url):
    """The full address to send to: as typed, if it ends in /audio/speech; else the base an OpenAI client takes
    (…/v1) with /audio/speech after it; a bare host gets /v1/audio/speech. '' for none."""
    u = (url or '').strip()
    if not u:
        return ''
    if '://' not in u:
        u = 'http://' + u
    try:
        p = urllib.parse.urlsplit(u)
        p.port                                  # a port that is not a number raises here
    except ValueError:
        raise ValueError('That speech server address is not one the app can use') from None
    if p.scheme not in ('http', 'https') or not p.hostname:
        raise ValueError('The speech server address must start with http:// or https://')
    if p.username or p.password:
        raise ValueError('Put the key in the Key box, not in the address')
    path = p.path.rstrip('/')
    if not path.endswith('/audio/speech'):
        path = (path or '/v1') + '/audio/speech'
    return urllib.parse.urlunsplit((p.scheme, p.netloc, path, p.query, ''))


def is_local(url):
    """True when the server is on this computer or the home network (a private, loopback or Tailscale address, or
    a name such as localhost or nas.local); False for anything that may be on the internet."""
    try:
        host = (urllib.parse.urlsplit(endpoint(url)).hostname or '').lower()
    except ValueError:
        return False
    return local_host(host)


def local_host(host):
    """is_local for a host name or address alone (the AI connection asks the same)."""
    host = (host or '').lower()
    if not host:
        return False
    try:
        return not ipaddress.ip_address(host).is_global
    except ValueError:
        return host == 'localhost' or '.' not in host or host.endswith(LOCAL_ENDINGS)


def clean(body, before=None):
    """The speech settings in a settings request: {key: value} to save. An empty key box keeps the key saved, unless
    the address now points at another server (before: the settings saved till now): a key is never sent to a server
    it was not given for."""
    out = {}
    for k, most in FIELDS.items():
        if k not in body:
            continue
        v = body[k]
        if not isinstance(v, str):
            raise ValueError(f'{k} must be text')
        v = v.strip()
        if len(v) > most or any(ord(ch) < 32 for ch in v):
            raise ValueError(f'{k} is too long or holds a character it cannot')
        if k == 'speech_url' and v:
            endpoint(v)                         # refused here, not when a tip comes
        if k == 'speech_key' and not v:
            continue
        out[k] = v
    if 'speech_url' in out and 'speech_key' not in out and before and before.get('speech_key') \
            and host_of(out['speech_url']) != host_of(before.get('speech_url') or ''):
        out['speech_key'] = ''
    if body.get('speech_forget'):              # Remove: every speech setting, the key too
        out = {k: '' for k in FIELDS}
    return out


def host_of(url):
    try:
        return urllib.parse.urlsplit(endpoint(url)).netloc if url else ''
    except ValueError:
        return ''


def view(config, remote=False):
    """What the page is told. The phone hears only that a server is set; the key is never sent anywhere."""
    url = config.get('speech_url') or ''
    if remote:
        return {'on': bool(url)}
    return {'on': bool(url), 'url': url, 'model': config.get('speech_model') or '', 'voice': config.get('speech_voice') or '',
            'voice_zh': config.get('speech_voice_zh') or '', 'key': bool(config.get('speech_key')),
            'local': is_local(url) if url else True}


def speak(config, text, lang='en'):
    """The sound of text read by the server set in config: (bytes, content type)."""
    url = endpoint(config.get('speech_url'))
    if not url:
        raise SpeechError('No speech server is set')
    text = ' '.join(str(text or '').split())
    if not text:
        raise ValueError('nothing to say')
    if len(text) > MAX_TEXT:
        raise ValueError('that is too long to read out')
    voice = (lang == 'zh' and config.get('speech_voice_zh')) or config.get('speech_voice') or VOICE
    body = {'model': config.get('speech_model') or MODEL, 'input': text, 'voice': voice, 'response_format': 'mp3'}
    req = urllib.request.Request(url, data=json.dumps(body).encode('utf-8'), method='POST',
                                 headers={'Content-Type': 'application/json', 'User-Agent': 'elevendash'})
    if config.get('speech_key'):
        req.add_unredirected_header('Authorization', 'Bearer ' + config['speech_key'])   # never sent on to a redirect
    host = urllib.parse.urlsplit(url).netloc
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            ctype = r.headers.get_content_type()
            sound = r.read(MAX_SOUND + 1)
    except urllib.error.HTTPError as e:
        why = {401: ': check the key', 403: ': check the key', 404: ': check the address',
               400: ': check the model and voice', 422: ': check the model and voice'}.get(e.code, '')
        raise SpeechError(f'The speech server at {host} answered {e.code}{why}') from None
    except (urllib.error.URLError, OSError) as e:
        reason = getattr(e, 'reason', e)
        if 'timed out' in str(reason):
            raise SpeechError(f'The speech server at {host} did not answer within {TIMEOUT} seconds') from None
        raise SpeechError(f'The speech server at {host} does not answer. Is it running?') from None
    if len(sound) > MAX_SOUND:
        raise SpeechError('The speech server sent more than a tip could need')
    if not sound or not (ctype.startswith('audio/') or ctype == 'application/octet-stream'):
        raise SpeechError(f'The speech server at {host} did not send back sound: check the address')
    return sound, ctype if ctype.startswith('audio/') else 'audio/mpeg'
